# ui/styles.py
from pathlib import Path


def _scale_px(value, scale):
    """Умножает пиксели на коэффициент, округляет."""
    return int(round(value * scale))


# Цветовые схемы. Один словарь на тему — используется и в QSS,
# и в отрисовке категорий/иконок, чтобы всё выглядело цельно.
PALETTES = {
    'light': {
        'bg': '#f1f5f9',
        'surface': '#ffffff',
        'surface_alt': '#f8fafc',
        'header': '#ffffff',
        'border': '#e2e8f0',
        'border_strong': '#cbd5e1',
        'text': '#0f172a',
        'text_dim': '#64748b',
        'text_muted': '#94a3b8',
        'accent': '#2563eb',
        'accent_hover': '#1d4ed8',
        'accent_pressed': '#1e40af',
        'accent_text': '#2563eb',
        'focus': '#2563eb',
        'accent_soft': '#eff6ff',
        'accent_soft_border': '#bfdbfe',
        'selected_bg': '#eff6ff',
        'selected_text': '#1d4ed8',
        'selected_border': '#bfdbfe',
        'success': '#15803d',
        'success_hover': '#166534',
        'success_pressed': '#14532d',
        'danger': '#dc2626',
        'danger_hover': '#b91c1c',
        'danger_text': '#b91c1c',
        'warning_bg': '#fffbeb',
        'warning_border': '#fcd34d',
        'warning_text': '#92400e',
        'input_bg': '#ffffff',
        'hover_bg': '#f1f5f9',
        'scroll': '#cbd5e1',
        'scroll_hover': '#94a3b8',
        'disabled_bg': '#e2e8f0',
        'disabled_fg': '#94a3b8',
        'status_ok': '#16a34a',
        'status_warn': '#d97706',
        'status_off': '#94a3b8',
        'on_accent': '#ffffff',
    },
    'dark': {
        'bg': '#0f1115',
        'surface': '#181c23',
        'surface_alt': '#20252e',
        'header': '#14181f',
        'border': '#262c37',
        'border_strong': '#374151',
        'text': '#f1f5f9',
        'text_dim': '#94a3b8',
        'text_muted': '#64748b',
        'accent': '#2563eb',
        'accent_hover': '#1d4ed8',
        'accent_pressed': '#1e40af',
        'accent_text': '#60a5fa',
        'focus': '#60a5fa',
        'accent_soft': '#1e3a5f',
        'accent_soft_border': '#1d4ed8',
        'selected_bg': '#1e3a5f',
        'selected_text': '#dbeafe',
        'selected_border': '#3b82f6',
        'success': '#15803d',
        'success_hover': '#16a34a',
        'success_pressed': '#14532d',
        'danger': '#dc2626',
        'danger_hover': '#ef4444',
        'danger_text': '#f87171',
        'warning_bg': '#3a2e12',
        'warning_border': '#a16207',
        'warning_text': '#fcd34d',
        'input_bg': '#12161c',
        'hover_bg': '#222834',
        'scroll': '#334155',
        'scroll_hover': '#475569',
        'disabled_bg': '#262c37',
        'disabled_fg': '#64748b',
        'status_ok': '#4ade80',
        'status_warn': '#fbbf24',
        'status_off': '#64748b',
        'on_accent': '#ffffff',
    },
}


def get_palette(theme: str) -> dict:
    return dict(PALETTES.get(theme, PALETTES['light']))


def _asset_url(name: str) -> str:
    """url(...) для картинки из assets/icons; пустая строка, если файла нет."""
    try:
        from paths import assets_dir
        path = Path(assets_dir()) / 'icons' / name
        if path.exists():
            return f'url("{path.as_posix()}")'
    except Exception:
        pass
    return 'url()'


def build_qss(theme: str, scale: float = 1.0) -> str:
    """
    Собирает QSS под тему и масштаб.
    theme: 'light' | 'dark'
    scale: 1.0 — обычный, 1.25 — крупный, 1.5 — очень крупный
    """
    c = get_palette(theme)

    # Размеры
    base_font = _scale_px(14, scale)
    small_font = _scale_px(12, scale)
    tiny_font = _scale_px(11, scale)
    title_font = _scale_px(22, scale)
    subtitle_font = _scale_px(15, scale)
    section_font = _scale_px(16, scale)
    brand_font = _scale_px(19, scale)
    card_title_font = _scale_px(16, scale)
    card_meta_font = _scale_px(13, scale)
    badge_font = _scale_px(11, scale)

    btn_pad_v = _scale_px(8, scale)
    btn_pad_h = _scale_px(16, scale)
    btn_min_h = _scale_px(26, scale)
    btn_radius = _scale_px(10, scale)
    touch = _scale_px(44, scale)
    step = _scale_px(40, scale)
    btn_font = _scale_px(14, scale)

    field_pad_v = _scale_px(8, scale)
    field_pad_h = _scale_px(12, scale)
    field_min_h = _scale_px(24, scale)
    arrow_w = _scale_px(14, scale)
    arrow_sz = _scale_px(12, scale)
    spin_btn_w = _scale_px(28, scale)
    check_sz = _scale_px(20, scale)
    scroll_w = _scale_px(12, scale)
    scroll_r = _scale_px(4, scale)

    chevron_down = _asset_url('chevron-down.svg')
    chevron_up = _asset_url('chevron-up.svg')
    check_white = _asset_url('check-white.svg')

    return f"""
* {{ font-family: 'Segoe UI', Arial; font-size: {base_font}px; }}

QMainWindow, QWidget#centralWidget {{
    background-color: {c['bg']};
    color: {c['text']};
}}

QFrame#header {{ background-color: {c['header']}; border-bottom: 1px solid {c['border']}; }}
QFrame#topbar, QFrame#topbar2 {{ background: transparent; border: none; }}
QLabel#warnBanner {{
    background-color: {c['warning_bg']};
    color: {c['warning_text']};
    border-bottom: 1px solid {c['warning_border']};
    padding: {_scale_px(8, scale)}px 16px;
    font-weight: 600;
    font-size: {small_font}px;
}}
QFrame#sidebar {{
    background-color: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: {_scale_px(14, scale)}px;
}}
QWidget#gridContainer, QWidget#chipsInner {{ background: transparent; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ border: none; background: transparent; }}
QScrollArea#chipBar {{ background: transparent; border: none; }}

QLabel {{ color: {c['text']}; background: transparent; }}
QLabel#brand {{
    color: {c['accent_text']};
    font-size: {brand_font}px;
    font-weight: 800;
}}
QLabel.title {{ font-size: {title_font}px; font-weight: 800; color: {c['text']}; }}
QLabel.subtitle {{ font-size: {subtitle_font}px; color: {c['text_dim']}; }}
QLabel.field-label {{ color: {c['text_dim']}; font-size: {small_font}px; font-weight: 600; }}
QLabel.section-title {{ font-size: {section_font}px; font-weight: 700; color: {c['text']}; }}
QLabel.sidebar-title {{ font-size: {small_font}px; font-weight: 700; color: {c['text_dim']}; }}
QLabel.hint {{ color: {c['text_dim']}; font-size: {tiny_font}px; }}
QLabel.empty {{ color: {c['text_dim']}; font-size: {subtitle_font}px; padding: 48px; }}
QLabel.item-title {{ font-size: {_scale_px(15, scale)}px; font-weight: 600; color: {c['text']}; }}
QLabel.item-sub {{ font-size: {small_font}px; color: {c['text_dim']}; }}
QLabel.item-muted {{ color: {c['text_muted']}; }}
QLabel.status-badge {{ font-size: {badge_font}px; color: white; padding: 3px 10px;
                       border-radius: 9px; font-weight: 600; }}
QLabel.blocked-title {{ font-size: {_scale_px(21, scale)}px; font-weight: 800;
                        color: {c['danger_text']}; }}
QLabel.blocked-text {{ font-size: {subtitle_font}px; color: {c['text_dim']}; }}
QLabel.blocked-icon {{ font-size: {_scale_px(64, scale)}px; }}
QLabel.blocked-placeholder {{ font-size: {_scale_px(17, scale)}px; color: {c['text_dim']};
                              padding: 60px; }}

QPushButton {{
    background-color: {c['accent']};
    color: {c['on_accent']};
    border: 1px solid transparent;
    padding: {btn_pad_v}px {btn_pad_h}px;
    border-radius: {btn_radius}px;
    font-size: {btn_font}px;
    font-weight: 600;
    min-height: {btn_min_h}px;
}}
QPushButton:hover {{ background-color: {c['accent_hover']}; }}
QPushButton:pressed {{ background-color: {c['accent_pressed']}; }}
QPushButton:disabled {{ background-color: {c['disabled_bg']}; color: {c['disabled_fg']};
                        border-color: transparent; }}

QPushButton.secondary {{ background-color: {c['surface_alt']}; color: {c['text']};
                         border: 1px solid {c['border_strong']}; }}
QPushButton.secondary:hover {{ background-color: {c['hover_bg']}; border-color: {c['text_muted']}; }}
QPushButton.secondary:pressed {{ background-color: {c['border']}; }}
QPushButton.secondary:checked {{ background-color: {c['selected_bg']}; color: {c['selected_text']};
                                 border-color: {c['selected_border']}; }}
QPushButton.secondary:disabled {{ background-color: {c['disabled_bg']}; color: {c['disabled_fg']};
                                  border-color: transparent; }}

QPushButton.success {{ background-color: {c['success']}; color: {c['on_accent']};
                       border-color: transparent; }}
QPushButton.success:hover {{ background-color: {c['success_hover']}; }}
QPushButton.success:pressed {{ background-color: {c['success_pressed']}; }}
QPushButton.success:disabled {{ background-color: {c['disabled_bg']}; color: {c['disabled_fg']}; }}

QPushButton.danger {{ background-color: {c['danger']}; color: white; border-color: transparent; }}
QPushButton.danger:hover {{ background-color: {c['danger_hover']}; }}
QPushButton.danger:disabled {{ background-color: {c['disabled_bg']}; color: {c['disabled_fg']}; }}

QPushButton.icon-btn {{
    padding: 0;
    min-width: {touch}px;
    max-width: {touch}px;
    min-height: {touch}px;
    max-height: {touch}px;
    border-radius: {_scale_px(12, scale)}px;
    background-color: {c['surface_alt']};
    color: {c['text']};
    border: 1px solid {c['border']};
    font-size: {_scale_px(15, scale)}px;
    font-weight: 700;
}}
QPushButton.icon-btn:hover {{ background-color: {c['hover_bg']}; border-color: {c['border_strong']}; }}
QPushButton.icon-btn:pressed {{ background-color: {c['border']}; }}
QPushButton.icon-btn:checked {{ background-color: {c['selected_bg']}; color: {c['selected_text']};
                                border-color: {c['selected_border']}; }}
QPushButton.icon-btn:disabled {{ background-color: {c['disabled_bg']}; color: {c['disabled_fg']};
                                 border-color: transparent; }}

QPushButton[compact="true"] {{
    padding: 0;
    min-width: {touch}px;
    max-width: {touch}px;
    min-height: {touch}px;
    max-height: {touch}px;
}}

QPushButton.chip {{
    background-color: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: {_scale_px(21, scale)}px;
    padding: {_scale_px(6, scale)}px {_scale_px(16, scale)}px;
    min-height: {_scale_px(28, scale)}px;
    font-size: {_scale_px(13, scale)}px;
    font-weight: 500;
}}
QPushButton.chip:hover {{ background-color: {c['hover_bg']}; border-color: {c['focus']}; }}
QPushButton.chip:checked {{ background-color: {c['accent']}; color: {c['on_accent']};
                            border-color: {c['accent']}; }}
QPushButton.chip:checked:hover {{ background-color: {c['accent_hover']}; }}

QPushButton.step-btn {{
    padding: 0;
    min-width: {step}px;
    max-width: {step}px;
    min-height: {step}px;
    max-height: {step}px;
    border-radius: {_scale_px(10, scale)}px;
    background-color: {c['surface_alt']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    font-size: {_scale_px(18, scale)}px;
    font-weight: 700;
}}
QPushButton.step-btn:hover {{ background-color: {c['hover_bg']}; border-color: {c['accent']}; }}
QPushButton.step-btn:pressed {{ background-color: {c['border']}; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit,
QTextEdit, QTextBrowser, QDateEdit, QDateTimeEdit {{
    background-color: {c['input_bg']};
    border: 1px solid {c['border_strong']};
    border-radius: {btn_radius}px;
    padding: {field_pad_v}px {field_pad_h}px;
    color: {c['text']};
    selection-background-color: {c['accent']};
    selection-color: {c['on_accent']};
    min-height: {field_min_h}px;
    font-size: {base_font}px;
}}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
    border-color: {c['text_muted']};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QPlainTextEdit:focus, QTextEdit:focus, QTextBrowser:focus {{
    border-color: {c['focus']};
    background-color: {c['input_bg']};
}}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    background-color: {c['disabled_bg']};
    color: {c['disabled_fg']};
    border-color: {c['border']};
}}
QLineEdit[echoMode="2"] {{ lineedit-password-character: 9679; }}

QComboBox {{ padding-right: {_scale_px(32, scale)}px; }}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: {_scale_px(32, scale)}px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: {chevron_down};
    width: {arrow_w}px;
    height: {arrow_w}px;
}}
QComboBox QAbstractItemView {{
    background: {c['surface']};
    border: 1px solid {c['border_strong']};
    border-radius: {_scale_px(8, scale)}px;
    padding: {_scale_px(4, scale)}px;
    selection-background-color: {c['selected_bg']};
    selection-color: {c['selected_text']};
    color: {c['text']};
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    min-height: {_scale_px(30, scale)}px;
    padding: {_scale_px(4, scale)}px {_scale_px(8, scale)}px;
    border-radius: {_scale_px(6, scale)}px;
}}

QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: {spin_btn_w}px;
    border-left: 1px solid {c['border']};
    border-top-right-radius: {btn_radius}px;
    background: {c['surface_alt']};
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: {spin_btn_w}px;
    border-left: 1px solid {c['border']};
    border-bottom-right-radius: {btn_radius}px;
    background: {c['surface_alt']};
}}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background: {c['hover_bg']};
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: {chevron_up};
    width: {arrow_sz}px;
    height: {arrow_sz}px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: {chevron_down};
    width: {arrow_sz}px;
    height: {arrow_sz}px;
}}
QSpinBox[noButtons="true"], QDoubleSpinBox[noButtons="true"] {{
    padding-right: {field_pad_h}px;
}}

QCheckBox {{ color: {c['text']}; spacing: {_scale_px(8, scale)}px; background: transparent; }}
QCheckBox::indicator {{
    width: {check_sz}px;
    height: {check_sz}px;
    border: 1px solid {c['border_strong']};
    border-radius: {_scale_px(5, scale)}px;
    background: {c['input_bg']};
}}
QCheckBox::indicator:hover {{ border-color: {c['accent']}; }}
QCheckBox::indicator:checked {{
    background: {c['accent']};
    border-color: {c['accent']};
    image: {check_white};
}}
QCheckBox::indicator:disabled {{ background: {c['disabled_bg']}; border-color: {c['border']}; }}

QListWidget {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: {_scale_px(10, scale)}px;
    padding: {_scale_px(4, scale)}px;
    color: {c['text']};
    font-size: {base_font}px;
    outline: none;
}}
QListWidget::item {{
    padding: {_scale_px(8, scale)}px {_scale_px(10, scale)}px;
    border-radius: {_scale_px(8, scale)}px;
}}
QListWidget::item:hover {{ background: {c['hover_bg']}; }}
QListWidget::item:selected {{ background: {c['selected_bg']};
                              color: {c['selected_text']};
                              font-weight: 600; }}
QListWidget#catList {{
    background: transparent;
    border: none;
    padding: 0;
    border-radius: 0;
}}
QListWidget#catList::item {{ padding: 0; border-radius: 0; background: transparent; }}

QScrollArea {{ border: none; background: transparent; }}

QScrollBar:vertical {{
    background: transparent;
    width: {scroll_w}px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['scroll']};
    border-radius: {scroll_r}px;
    min-height: {_scale_px(32, scale)}px;
    margin: 2px;
}}
QScrollBar::handle:vertical:hover {{ background: {c['scroll_hover']}; }}
QScrollBar:horizontal {{
    background: transparent;
    height: {scroll_w}px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {c['scroll']};
    border-radius: {scroll_r}px;
    min-width: {_scale_px(32, scale)}px;
    margin: 2px;
}}
QScrollBar::handle:horizontal:hover {{ background: {c['scroll_hover']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea#chipBar QScrollBar:horizontal {{ height: {_scale_px(10, scale)}px; }}

QStatusBar {{
    background: {c['header']};
    border-top: 1px solid {c['border']};
    color: {c['text_dim']};
    font-size: {small_font}px;
}}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel {{ color: {c['text_dim']}; padding: 2px 6px; }}

QProgressDialog {{ background: {c['surface']}; color: {c['text']}; }}
QProgressBar {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: {_scale_px(6, scale)}px;
    min-height: {_scale_px(10, scale)}px;
    max-height: {_scale_px(10, scale)}px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: {_scale_px(6, scale)}px; }}

QDialog {{ background-color: {c['bg']}; color: {c['text']}; }}
QDialog QLabel {{ color: {c['text']}; }}
QDialog QLabel.hint {{ color: {c['text_dim']}; }}
QDialog QLabel.subtitle {{ color: {c['text_dim']}; }}
QDialog QLabel.field-label {{ color: {c['text_dim']}; }}

QMessageBox {{ background-color: {c['surface']}; }}
QMessageBox QLabel {{ color: {c['text']}; }}
QMessageBox QPushButton {{ min-width: {_scale_px(88, scale)}px; }}

QMenu {{
    background: {c['surface']};
    border: 1px solid {c['border_strong']};
    border-radius: {_scale_px(10, scale)}px;
    padding: {_scale_px(6, scale)}px;
    color: {c['text']};
}}
QMenu::item {{
    padding: {_scale_px(8, scale)}px {_scale_px(18, scale)}px {_scale_px(8, scale)}px {_scale_px(10, scale)}px;
    border-radius: {_scale_px(8, scale)}px;
    background: transparent;
}}
QMenu::item:selected {{ background: {c['selected_bg']}; color: {c['selected_text']}; }}
QMenu::item:disabled {{ color: {c['text_muted']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: {_scale_px(6, scale)}px {_scale_px(8, scale)}px; }}

QToolTip {{
    background-color: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    padding: {_scale_px(5, scale)}px {_scale_px(8, scale)}px;
    font-size: {small_font}px;
}}

QSplitter::handle {{ background: {c['border']}; }}

QFrame.card {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: {_scale_px(14, scale)}px;
}}
QFrame.card:hover {{ border-color: {c['focus']}; }}
QLabel.card-title {{ font-size: {card_title_font}px; font-weight: 700; color: {c['text']}; }}
QLabel.card-meta  {{ font-size: {card_meta_font}px; color: {c['text_dim']}; }}
QLabel.card-badge {{ font-size: {badge_font}px; font-weight: 700; color: white; }}

QFrame.cart-item {{
    background: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: {_scale_px(12, scale)}px;
}}
QFrame.cart-item:hover {{ border-color: {c['border_strong']}; }}

QFrame.card, QFrame.cart-item {{ border-style: solid; }}
"""


# Удобные алиасы (фиксированный масштаб — для совместимости)
MAIN_QSS = build_qss('light', 1.0)
DARK_QSS = build_qss('dark', 1.0)


def current_qss() -> str:
    """QSS под текущие тему и масштаб из настроек."""
    from settings import load_config, get_ui_scale
    cfg = load_config()
    return build_qss(cfg.get('theme', 'light'), get_ui_scale(cfg))


def current_palette() -> dict:
    """Палитра под текущую тему из настроек."""
    from settings import load_config
    cfg = load_config()
    return get_palette(cfg.get('theme', 'light'))
