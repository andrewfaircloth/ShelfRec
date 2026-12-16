"""
Runtime settings for the Shelfie API.

Everything that differs between your laptop and Render is read from
environment variables, so the same Docker image runs in both places.
"""

import os


def _env_list(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# Comma-separated list of origins allowed to call the API from a browser,
# e.g. "https://shelfie.vercel.app,http://localhost:3000". Use "*" to allow any.
ALLOWED_ORIGINS = _env_list("ALLOWED_ORIGINS", "http://localhost:3000")

# Optional shared secret. When set, every /scan request must send it in the
# X-API-Key header. Leave unset for local development.
API_KEY = os.getenv("API_KEY") or None

# Uploads larger than this are rejected before any processing happens.
MAX_UPLOAD_MB = float(os.getenv("MAX_UPLOAD_MB", "15"))

# Photos are shrunk so their longest side is at most this many pixels before
# scanning. Phone photos are often 4000px+, which makes OCR slow and memory
# hungry without improving accuracy much.
MAX_IMAGE_SIDE = int(os.getenv("MAX_IMAGE_SIDE", "2400"))

# How long finished scan results stay available from GET /scan/{job_id}.
JOB_TTL_SECONDS = int(os.getenv("JOB_TTL_SECONDS", "3600"))

# Hard cap on queued + finished jobs kept in memory.
MAX_JOBS = int(os.getenv("MAX_JOBS", "500"))


# -------------------- Scanner tuning --------------------

# Overrides merged on top of bookshelf_scanner/config/extractor.yml, using the
# same structure as that file. Every step is disabled by default; enable the
# ones that help with your photos (run ConfigOptimizer offline to find good
# values) and paste them here. Example:
#
#   "steps": {
#       "shadow_removal": {
#           "enabled": True,
#           "parameters": {
#               "shadow_kernel_size": {"value": 23},
#               "shadow_median_blur": {"value": 15},
#           },
#       },
#   },
EXTRACTOR_CONFIG_OVERRIDE: dict = {
    "easyocr": {
        # Spine text runs sideways, so OCR also tries each crop rotated 90 and
        # 270 degrees. The yml's extra 180 pass made scans ~15% slower and
        # matched fewer books on the sample shelf photo, so it's dropped here.
        "rotation_info": [90, 270],
    },
}

# Passed to FuzzyMatcher(...). Matches scoring under ~0.7 are often guesses;
# the website should show those as "maybe" rather than drop them.
FUZZY_MATCHER_CONFIG = {
    "max_matches": 3,
    "min_ocr_confidence": 0.1,
    "min_match_score": 0.6,
}
