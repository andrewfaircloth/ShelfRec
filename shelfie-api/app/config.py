# Fixed, pre-tuned preprocessing config for TextExtractor.run_headless_mode().
#
# Run ConfigOptimizer offline (locally, not in the API) against a representative
# batch of your own bookshelf photos, then paste the resulting values in here.
# This is what keeps a live HTTP request fast: no per-request parameter search.
EXTRACTOR_CONFIG_OVERRIDE = {
    "shadow_removal": {
        "enabled": True,
        "parameters": {
            "shadow_kernel_size": 23,
            "shadow_median_blur": 15,
        },
    },
    "color_clahe": {
        "enabled": True,
        "parameters": {
            "clip_limit": 2.0,
        },
    },
    # Add/adjust other steps (brightness, contrast, rotation) to match
    # whatever params.yml + ConfigOptimizer settled on for your images.
}

# Passed straight to FuzzyMatcher(...)
FUZZY_MATCHER_CONFIG = {
    "min_match_score": 0.8,
    "max_matches": 3,
    "min_ocr_confidence": 0.1,
}