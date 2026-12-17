# label_sizes.py
LABEL_SIZES = {
    "58x60": {
        "name": "58 × 60 мм",
        "width_mm": 58,
        "height_mm": 60,
        "layout": {
            "top_pad":        1.0,
            "name_h":         7.0,
            "name_gap":       0.5,
            "date_label_h":   4.0,
            "date_value_h":   5.5,
            "line_gap_after": 1.5,
            "row_h":          5.0,
            "goden_label_h":  4.0,
            "exp_value_h":    6.0,
            "footer_h":       4.0,
        },
        "fonts": {
            "name_max_mm":  5.29,
            "name_min_mm":  2.0,
            "label_mm":     2.90,
            "value_mm":     3.96,
            "footer_mm":    2.90,
            "goden_mm":     3.17,
            "value_min_mm": 2.5,
        },
    },
    "58x40": {
        "name": "58 × 40 мм",
        "width_mm": 58,
        "height_mm": 40,
        "layout": {
            "top_pad":        0.5,
            "name_h":         5.0,
            "name_gap":       0.3,
            "date_label_h":   3.2,
            "date_value_h":   4.2,
            "line_gap_after": 1.0,
            "row_h":          4.0,
            "goden_label_h":  3.2,
            "exp_value_h":    4.5,
            "footer_h":       3.2,
        },
        "fonts": {
            "name_max_mm":  4.2,
            "name_min_mm":  1.8,
            "label_mm":     2.2,
            "value_mm":     3.0,
            "footer_mm":    2.2,
            "goden_mm":     2.4,
            "value_min_mm": 2.0,
        },
    },
}

DEFAULT_SIZE_KEY = "58x60"


def get_size(key: str) -> dict:
    return LABEL_SIZES.get(key, LABEL_SIZES[DEFAULT_SIZE_KEY])