"""
In-memory wrapper around the vendored bookshelf_scanner package.

The scanner was written as a set of command-line steps that hand data to each
other through files on disk (segmenter.json -> optimizer.json -> matcher.json).
For a web API that's slow and unsafe when two scans overlap, so this module
calls the same building blocks directly and passes numpy arrays between them:

    photo -> BookSegmenter.segment_image -> one image per spine
          -> TextExtractor preprocessing steps + EasyOCR -> text per spine
          -> FuzzyMatcher.match_text against books.duckdb -> likely titles

Nothing here writes to disk, and the models are loaded once per process.
"""

from __future__ import annotations

import io
import logging
import threading
import time

import cv2
import duckdb
import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()  # lets PIL open iPhone HEIC photos

from bookshelf_scanner import BookSegmenter, FuzzyMatcher, TextExtractor
from bookshelf_scanner.core.fuzzy_matcher.matcher import BookRecord
from bookshelf_scanner.core.text_extractor.extractor import PROCESSING_FUNCTIONS

from .config import EXTRACTOR_CONFIG_OVERRIDE, FUZZY_MATCHER_CONFIG, MAX_IMAGE_SIDE
from .schemas import BookMatch, OcrText, ScanResult, Spine

log = logging.getLogger("shelfie.pipeline")

# OCR fragments with fewer letters than this ("1", "8", ";") are ignored.
MIN_LETTERS_PER_TEXT = 3
# A spine needs at least this many letters of text before we try to match it.
MIN_LETTERS_PER_SPINE = 5


class InvalidImageError(ValueError):
    """Raised when the uploaded bytes can't be decoded as an image."""


class ApiFuzzyMatcher(FuzzyMatcher):
    """
    FuzzyMatcher that also remembers each book's ISBN-13, so the website can
    link a match to Hardcover or its own database. Loading logic otherwise
    mirrors FuzzyMatcher.load_book_records.
    """

    def load_book_records(self):
        conn = duckdb.connect(str(self.reference_db_path), read_only=True)
        rows = conn.execute(
            "SELECT title, author, isbn13[1] FROM books "
            "WHERE title IS NOT NULL AND author IS NOT NULL"
        ).fetchall()
        conn.close()

        unique: dict[tuple[str, str], tuple[str, str, str | None]] = {}
        for title, author, isbn13 in rows:
            key = (title.strip().lower(), author.strip().lower())
            if key not in unique:
                unique[key] = (title.strip(), author.strip(), isbn13)

        self.book_records = [BookRecord(title=t, author=a) for t, a, _ in unique.values()]
        self.isbn13_by_index = [isbn for _, _, isbn in unique.values()]
        self.candidate_strings = [
            self.preprocess_text(f"{r.title} {r.author}") for r in self.book_records
        ]
        self._index_by_record = {
            (r.title, r.author): i for i, r in enumerate(self.book_records)
        }
        log.info("Loaded %d unique books for matching", len(self.book_records))

    def isbn13_for(self, title: str, author: str) -> str | None:
        idx = self._index_by_record.get((title, author))
        return self.isbn13_by_index[idx] if idx is not None else None


class ScanPipeline:
    """Holds the loaded models. Create once, then call scan() per photo."""

    def __init__(self):
        started = time.perf_counter()

        self.segmenter = BookSegmenter()

        # TextExtractor's constructor loads extractor.yml and the EasyOCR
        # reader. We reuse both but run the preprocessing ourselves, because
        # its own perform_ocr()/process_image() take file paths and cache
        # every image they see, which leaks memory in a long-running server.
        self.extractor = TextExtractor()
        self.config = self.extractor.merge_steps_config(
            config_override=EXTRACTOR_CONFIG_OVERRIDE or None
        ).config_dict

        self.matcher = ApiFuzzyMatcher(**FUZZY_MATCHER_CONFIG)
        self.matcher.load_book_records()

        # EasyOCR/torch aren't safe to drive from several threads at once.
        self._lock = threading.Lock()

        log.info("Scan pipeline ready in %.1fs", time.perf_counter() - started)

    # -------------------- public --------------------

    def scan(self, image_bytes: bytes) -> ScanResult:
        image = decode_image(image_bytes, max_side=MAX_IMAGE_SIDE)
        started = time.perf_counter()

        with self._lock:
            crops, bboxes, confidences = self._segment(image)
            spines: list[Spine] = []

            # Left-to-right reading order along the shelf.
            order = sorted(range(len(crops)), key=lambda i: (bboxes[i][0], bboxes[i][1]))

            for position, i in enumerate(order):
                crop = crops[i]
                if crop.size == 0:
                    continue

                ocr = self._ocr(crop)
                texts = self.matcher.combine_texts(
                    [
                        {"text": t.text, "confidence": t.confidence}
                        for t in ocr
                        if _letter_count(t.text) >= MIN_LETTERS_PER_TEXT
                    ]
                )
                # Too little text to identify a book reliably: a lone "1" or
                # "8" otherwise fuzzy-matches "Vol. 8" titles at 100%.
                enough = sum(_letter_count(t) for t in texts) >= MIN_LETTERS_PER_SPINE
                matches = self._match(texts) if enough else []

                spines.append(
                    Spine(
                        index=position,
                        bbox=[int(v) for v in bboxes[i]],
                        detection_confidence=round(float(confidences[i]), 4),
                        ocr=ocr,
                        matches=matches,
                    )
                )

        height, width = image.shape[:2]
        return ScanResult(
            image_width=width,
            image_height=height,
            spines_detected=len(spines),
            spines_matched=sum(1 for s in spines if s.matches),
            processing_seconds=round(time.perf_counter() - started, 2),
            spines=spines,
        )

    # -------------------- steps --------------------

    def _segment(self, image: np.ndarray):
        """
        Equivalent to BookSegmenter.segment_image, with two fixes:

        * Memory. YOLOModel.post_process upsamples every book's mask to full
          photo size at once (100 books x 2400x1800 floats is ~1.8 GB, then
          copied again), peaking above 4 GB. Here each mask is built for its
          own box only, so a scan stays well under 1 GB.
        * Edge books. Boxes touching the photo edge can start at a negative
          coordinate, which segment_image turns into an empty crop. Boxes are
          clamped to the photo instead.
        """
        yolo = self.segmenter.yolo
        height, width = image.shape[:2]

        output0, output1 = yolo.inference(yolo.preprocess(image))
        predictions = np.squeeze(output0).T  # [anchors, 4 + classes + mask_dim]
        prototypes = np.squeeze(output1)     # [mask_dim, mh, mw]
        mask_dim, proto_h, proto_w = prototypes.shape
        scores = predictions[:, 4]
        boxes = predictions[:, :4]
        coefficients = predictions[:, 5 : 5 + mask_dim]

        keep = cv2.dnn.NMSBoxes(
            bboxes=boxes.tolist(),
            scores=scores.tolist(),
            score_threshold=yolo.confidence_threshold,
            nms_threshold=yolo.iou_threshold,
        )

        sx, sy = width / 640, height / 640
        crops, bboxes, confidences = [], [], []
        flat_protos = prototypes.reshape(mask_dim, -1)

        for i in np.array(keep).flatten():
            cx, cy, w, h = boxes[i]
            x1 = max(0, int((cx - w / 2) * sx))
            y1 = max(0, int((cy - h / 2) * sy))
            x2 = min(width, int((cx + w / 2) * sx))
            y2 = min(height, int((cy + h / 2) * sy))
            if x2 - x1 < 4 or y2 - y1 < 4:
                continue

            # This book's low-res mask, sampled only over its own box. The
            # affine map matches what a full-size cv2.resize would produce.
            logits = (coefficients[i] @ flat_protos).reshape(proto_h, proto_w)
            probs = (1.0 / (1.0 + np.exp(-logits))).astype(np.float32)
            kx, ky = proto_w / width, proto_h / height
            to_proto = np.float32([
                [kx, 0, (x1 + 0.5) * kx - 0.5],
                [0, ky, (y1 + 0.5) * ky - 0.5],
            ])
            mask_probs = cv2.warpAffine(
                probs, to_proto, (x2 - x1, y2 - y1),
                flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                borderMode=cv2.BORDER_REPLICATE,
            )
            mask = (mask_probs > 0.5).astype(np.uint8)

            crop = image[y1:y2, x1:x2]
            if mask.any():
                crop = cv2.bitwise_and(crop, crop, mask=mask)

            crops.append(crop)
            bboxes.append([x1, y1, x2, y2])
            confidences.append(float(scores[i]))

        return crops, bboxes, confidences

    def _preprocess(self, crop: np.ndarray) -> np.ndarray:
        """Apply the enabled steps from extractor.yml (+ overrides) in order."""
        image = crop.copy()
        for step_name, step in self.config["steps"].items():
            if not step.get("enabled", False):
                continue
            func = PROCESSING_FUNCTIONS.get(step_name)
            if func is None:
                continue
            params = {
                name: {"value": p["value"]}
                for name, p in (step.get("parameters") or {}).items()
            }
            image = func(image, params)
        return image

    def _ocr(self, crop: np.ndarray) -> list[OcrText]:
        processed = self._preprocess(crop)
        easyocr_cfg = self.config["easyocr"]
        results = self.extractor.reader.readtext(
            np.ascontiguousarray(processed[..., ::-1]),  # BGR -> RGB
            decoder=easyocr_cfg["decoder"],
            rotation_info=easyocr_cfg["rotation_info"],
        )
        return [
            OcrText(text=str(text), confidence=round(float(conf), 4))
            for _, text, conf in results
        ]

    def _match(self, texts: list[str]) -> list[BookMatch]:
        return [
            BookMatch(
                title=m["title"],
                author=m["author"],
                isbn13=self.matcher.isbn13_for(m["title"], m["author"]),
                score=round(float(m["score"]), 4),
            )
            for m in self.matcher.match_text(texts)
        ]


def _letter_count(text: str) -> int:
    return sum(ch.isalpha() for ch in text)


def decode_image(image_bytes: bytes, max_side: int) -> np.ndarray:
    """
    Decode upload bytes into a BGR numpy array, honoring the EXIF rotation
    that phones write (otherwise portrait photos arrive sideways), and shrink
    very large photos.
    """
    try:
        with Image.open(io.BytesIO(image_bytes)) as pil:
            pil = ImageOps.exif_transpose(pil).convert("RGB")
            if max_side and max(pil.size) > max_side:
                pil.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            rgb = np.asarray(pil)
    except Exception as exc:  # PIL raises several different types
        raise InvalidImageError("Could not read the uploaded file as an image") from exc

    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
