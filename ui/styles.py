# ui/styles.py


def _scale_px(value, scale):
    """Умножает пиксели на коэффициент, округляет."""
    return int(round(value * scale))


def build_qss(theme: str, scale: float = 1.0) -> str:
    """
    Собирает QSS под тему и масштаб.
    theme: 'light' | 'dark'
    scale: 1.0 — обычный, 1.25 — крупный, 1.5 — очень крупный
    """
    if theme == 'dark':
        bg        = '#1a1d21'
        bg_top    = '#24282e'
        bg_field  = '#2f343b'
        border    = '#343a40'
        border2   = '#454c55'
        text      = '#e6e8eb'
        text_dim  = '#9aa4af'
        accent    = '#4dabf7'
        sidebar   = '#24282e'
        hover_bg  = '#2f343b'
        btn_sec   = '#343a40'
        btn_sec_h = '#3d444d'
        list_sel  = '#1c4b8e'
        list_sel_t = '#d0e2ff'
        disabled_bg = '#3a3f46'
        disabled_fg = '#7d868e'
    else:
        bg        = '#f5f7fa'
        bg_top    = '#ffffff'
        bg_field  = '#ffffff'
        border    = '#e9ecef'
        border2   = '#ced4da'
        text      = '#212529'
        text_dim  = '#6c757d'
        accent    = '#0d6efd'
        sidebar   = '#ffffff'
        hover_bg  = '#f1f5fb'
        btn_sec   = '#eef1f5'
        btn_sec_h = '#e2e6ea'
        list_sel  = '#e7f1ff'
        list_sel_t = '#0d6efd'
        disabled_bg = '#b6c2cf'
        disabled_fg = '#f2f4f7'

    base_font   = _scale_px(14, scale)
    small_font  = _scale_px(12, scale)
    tiny_font   = _scale_px(11, scale)
    title_font  = _scale_px(22, scale)
    subtitle_font = _scale_px(16, scale)
    brand_font  = _scale_px(20, scale)
    card_title_font = _scale_px(18, scale)
    card_meta_font = _scale_px(13, scale)

    btn_pad_v   = _scale_px(8, scale)
    btn_pad_h   = _scale_px(14, scale)
    btn_radius  = _scale_px(8, scale)

    icon_min    = _scale_px(36, scale)
    icon_max    = _scale_px(36, scale)
    icon_h      = _scale_px(34, scale)

    field_pad_v = _scale_px(6, scale)
    field_pad_h = _scale_px(10, scale)

    return f"""
* {{ font-family: 'Segoe UI', Arial; font-size: {base_font}px; }}

QMainWindow, QWidget#centralWidget {{
    background-color: {bg};
    color: {text};
}}

QFrame#topbar {{ background-color: {bg_top}; border-bottom: 1px solid {border}; }}
QFrame#topbar2 {{ background-color: {bg_top}; border-bottom: 1px solid {border}; }}
QFrame#sidebar {{ background-color: {sidebar}; border: 1px solid {border}; border-radius: 10px; }}

QLabel#brand {{
    color: {accent};
    font-size: {brand_font}px;
    font-weight: 800;
    padding-right: 6px;
}}

QLabel {{ color: {text}; background: transparent; }}
QLabel.title {{ font-size: {title_font}px; font-weight: 800; color: {text}; }}
QLabel.subtitle {{ font-size: {subtitle_font}px; color: {text_dim}; }}
QLabel.field-label {{ color: {text_dim}; font-size: {small_font}px; font-weight: 600; }}
QLabel.hint {{ color: {text_dim}; font-size: {tiny_font}px; }}
QLabel.empty {{ color: {text_dim}; font-size: {subtitle_font}px; padding: 40px; }}
QLabel.item-title {{ font-size: {_scale_px(15, scale)}px; font-weight: 600; color: {text}; }}
QLabel.item-sub {{ font-size: {small_font}px; color: {text_dim}; }}
QLabel.status-badge {{ font-size: {tiny_font}px; color: white; padding: 2px 8px;
                       border-radius: 8px; }}
QLabel.blocked-title {{ font-size: {_scale_px(22, scale)}px; font-weight: 800;
                        color: #dc3545; }}
QLabel.blocked-text {{ font-size: {subtitle_font}px; color: {text_dim}; }}
QLabel.blocked-icon {{ font-size: {_scale_px(64, scale)}px; }}
QLabel.blocked-placeholder {{ font-size: {_scale_px(18, scale)}px; color: #dc3545;
                              padding: 60px; }}

QPushButton {{
    background-color: #0d6efd;
    color: white;
    border: none;
    padding: {btn_pad_v}px {btn_pad_h}px;
    border-radius: {btn_radius}px;
    font-weight: 600;
    min-height: {_scale_px(30, scale)}px;
}}
QPushButton:hover {{ background-color: #0b5ed7; }}
QPushButton:pressed {{ background-color: #0a58ca; }}
QPushButton:disabled {{ background-color: {disabled_bg}; color: {disabled_fg}; }}

QPushButton.secondary {{ background-color: {btn_sec}; color: {text}; }}
QPushButton.secondary:hover {{ background-color: {btn_sec_h}; }}
QPushButton.secondary:checked {{ background-color: {list_sel}; color: {list_sel_t}; }}

QPushButton.success {{ background-color: #198754; }}
QPushButton.success:hover {{ background-color: #157347; }}
QPushButton.danger {{ background-color: #dc3545; }}
QPushButton.danger:hover {{ background-color: #bb2d3b; }}

QPushButton.icon-btn {{
    min-width: {icon_min}px;
    max-width: {icon_max}px;
    min-height: {icon_h}px;
    padding: 0;
    font-size: {_scale_px(18, scale)}px;
}}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit,
QTextEdit, QTextBrowser, QDateEdit, QDateTimeEdit {{
    background-color: {bg_field};
    border: 1px solid {border2};
    border-radius: {btn_radius}px;
    padding: {field_pad_v}px {field_pad_h}px;
    color: {text};
    selection-background-color: #0d6efd;
    selection-color: white;
    min-height: {_scale_px(22, scale)}px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus, QTextBrowser:focus {{ border-color: {accent}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{
    background: {bg_field};
    border: 1px solid {border2};
    selection-background-color: {list_sel};
    selection-color: {list_sel_t};
    color: {text};
    outline: none;
}}

QListWidget {{
    background: {sidebar};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 4px;
    color: {text};
    font-size: {base_font}px;
    outline: none;
}}
QListWidget::item {{ padding: {_scale_px(8, scale)}px {_scale_px(12, scale)}px;
                     border-radius: 4px; }}
QListWidget::item:hover {{ background: {hover_bg}; }}
QListWidget::item:selected {{ background: {list_sel};
                              color: {list_sel_t};
                              font-weight: 600; }}

QScrollArea {{ border: none; background: transparent; }}

QStatusBar {{ background: {bg_top}; border-top: 1px solid {border}; color: {text_dim};
              font-size: {small_font}px; }}

QProgressDialog {{ background: {bg_top}; color: {text}; }}

QDialog {{ background-color: {bg}; color: {text}; }}

QMessageBox {{ background-color: {bg_top}; }}
QMessageBox QLabel {{ color: {text}; }}
QMessageBox QPushButton {{ min-width: 80px; }}

QToolTip {{
    background-color: {bg_field};
    color: {text};
    border: 1px solid {border2};
    padding: 4px;
}}

QFrame.card {{ background: {sidebar}; border: 1px solid {border}; border-radius: 10px; }}
QFrame.card:hover {{ border-color: {accent}; background: {hover_bg}; }}
QLabel.card-title {{ font-size: {card_title_font}px; font-weight: 700; color: {text}; }}
QLabel.card-meta  {{ font-size: {card_meta_font}px; color: {text_dim}; }}
QLabel.card-badge {{ font-size: {small_font}px; font-weight: 600; color: white; }}

QFrame.cart-item {{ background: {sidebar}; border: 1px solid {border}; border-radius: 8px; }}
"""


# Удобные алиасы (фиксированный масштаб — для совместимости)
MAIN_QSS = build_qss('light', 1.0)
DARK_QSS = build_qss('dark', 1.0)


def current_qss() -> str:
    """QSS под текущие тему и масштаб из настроек."""
    from settings import load_config, get_ui_scale
    cfg = load_config()
    return build_qss(cfg.get('theme', 'light'), get_ui_scale(cfg))
