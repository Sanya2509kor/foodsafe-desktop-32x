# ui/icons.py
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt5.QtCore import Qt, QByteArray

from paths import assets_dir

try:
    from PyQt5.QtSvg import QSvgRenderer
except ImportError:  # pragma: no cover
    QSvgRenderer = None


def _icons_dir():
    """Папка с SVG-иконками."""
    return assets_dir() / 'icons'


# Кэш иконок, чтобы не перерисовывать
_CACHE = {}
_DOT_CACHE = {}


def icon(name: str, color: str = '#212529', size: int = 24) -> QIcon:
    """
    Загружает SVG-иконку и красит её в нужный цвет.
    name — без .svg, например 'printer'.
    """
    key = (name, color, size)
    if key in _CACHE:
        return _CACHE[key]

    path = _icons_dir() / f'{name}.svg'
    if not path.exists() or QSvgRenderer is None:
        icon_obj = QIcon()
        _CACHE[key] = icon_obj
        return icon_obj

    svg_text = path.read_text(encoding='utf-8')
    svg_text = svg_text.replace('currentColor', color)
    svg_bytes = QByteArray(svg_text.encode('utf-8'))

    renderer = QSvgRenderer(svg_bytes)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter)
    painter.end()

    # Приводим цвет к запрошенному (на случай жёстко заданных цветов в SVG)
    if color.lower() != '#212529':
        tinted = QPixmap(pixmap.size())
        tinted.fill(Qt.transparent)
        painter = QPainter(tinted)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.drawPixmap(0, 0, pixmap)
        painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), QColor(color))
        painter.end()
        pixmap = tinted

    icon_obj = QIcon(pixmap)
    _CACHE[key] = icon_obj
    return icon_obj


def pixmap(name: str, color: str = '#212529', size: int = 24) -> QPixmap:
    """Готовая QPixmap с иконкой (для QLabel)."""
    return icon(name, color, size).pixmap(size, size)


def dot_icon(color: str, size: int = 16) -> QIcon:
    """Круглый цветной маркер (для категорий)."""
    key = (color, size)
    if key in _DOT_CACHE:
        return _DOT_CACHE[key]

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(color))
    margin = max(1.0, size * 0.18)
    painter.drawEllipse(margin, margin, size - 2 * margin, size - 2 * margin)
    painter.end()

    result = QIcon(pm)
    _DOT_CACHE[key] = result
    return result
