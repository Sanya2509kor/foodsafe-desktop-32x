# label_renderer.py
from PyQt5.QtCore import Qt, QRect
from PyQt5.QtGui import (
    QPixmap, QPainter, QFont, QPen, QColor, QFontMetrics
)
from label_sizes import get_size, DEFAULT_SIZE_KEY
from label_templates import (
    default_template, normalize_template, apply_placeholders,
    has_non_empty_placeholder,
)

DPI = 203
MM_TO_PX = DPI / 25.4


def _mm(v: float) -> int:
    return int(round(v * MM_TO_PX))


def _make_font(mm_height: float, bold: bool = True) -> QFont:
    f = QFont('Arial')
    f.setPixelSize(max(1, int(round(mm_height * MM_TO_PX))))
    f.setBold(bold)
    return f


def _fit_font(text: str, base_mm: float, max_width_px: int,
              bold: bool = True, min_mm: float = 2.0) -> QFont:
    if min_mm > base_mm:
        min_mm = base_mm
    mm = base_mm
    while mm >= min_mm:
        f = _make_font(mm, bold=bold)
        fm = QFontMetrics(f)
        if fm.horizontalAdvance(text) <= max_width_px:
            return f
        mm -= 0.15
    return _make_font(min_mm, bold=bold)


def _elide(text: str, font: QFont, max_width_px: int) -> str:
    fm = QFontMetrics(font)
    if fm.horizontalAdvance(text) <= max_width_px:
        return text
    return fm.elidedText(text, Qt.ElideRight, max_width_px)


def render_label_pixmap(data: dict, size_key: str = DEFAULT_SIZE_KEY,
                        template=None) -> QPixmap:
    cfg = get_size(size_key)
    W_PX = int(round(cfg["width_mm"] * MM_TO_PX))
    H_PX = int(round(cfg["height_mm"] * MM_TO_PX))

    if template is None:
        tmpl = default_template(size_key)
    else:
        tmpl = normalize_template(template, size_key)

    pm = QPixmap(W_PX, H_PX)
    pm.fill(Qt.white)

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setRenderHint(QPainter.TextAntialiasing, True)

    black = QColor(0, 0, 0)
    p.setPen(black)

    align_map = {
        'left': Qt.AlignLeft,
        'center': Qt.AlignHCenter,
        'right': Qt.AlignRight,
    }

    for el in tmpl.get('elements', []):
        if not el.get('enabled', True):
            continue

        if el.get('kind') == 'line':
            y_px = _mm(el['y'])
            x1 = _mm(el['x'])
            x2 = _mm(el['x'] + el['w'])
            p.setPen(QPen(black, 2))
            p.drawLine(x1, y_px, x2, y_px)
            p.setPen(black)
            continue

        raw_text = el.get('text', '')
        if el.get('hide_if_empty') and not has_non_empty_placeholder(raw_text, data):
            continue

        text = apply_placeholders(raw_text, data)
        if el.get('uppercase'):
            text = text.upper()
        if el.get('hide_if_empty') and not text.strip():
            continue
        if not text:
            continue

        x_px = _mm(el['x'])
        y_px = _mm(el['y'])
        w_px = _mm(el['w'])
        h_px = _mm(el['h'])
        if w_px <= 0 or h_px <= 0:
            continue

        if el.get('fit', True):
            font = _fit_font(
                text, float(el['font_mm']), w_px,
                bold=bool(el.get('bold', True)),
                min_mm=float(el.get('min_font_mm', 2.0)),
            )
        else:
            font = _make_font(float(el['font_mm']),
                              bold=bool(el.get('bold', True)))

        text = _elide(text, font, w_px)
        p.setFont(font)
        align = align_map.get(el.get('align', 'center'), Qt.AlignHCenter)
        p.drawText(QRect(x_px, y_px, w_px, h_px),
                   align | Qt.AlignVCenter, text)

    p.end()
    return pm
