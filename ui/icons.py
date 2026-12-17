# ui/icons.py
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt5.QtCore import Qt, QByteArray
from PyQt5.QtSvg import QSvgRenderer

from paths import assets_dir


def _icons_dir():
    """Папка с SVG-иконками."""
    return assets_dir() / 'icons'


# Кэш иконок, чтобы не перерисовывать
_CACHE = {}


def icon(name: str, color: str = '#212529', size: int = 24) -> QIcon:
    """
    Загружает SVG-иконку и красит её в нужный цвет.
    name — без .svg, например 'printer'.
    """
    key = (name, color, size)
    if key in _CACHE:
        return _CACHE[key]

    path = _icons_dir() / f'{name}.svg'
    if not path.exists():
        icon_obj = QIcon()
        _CACHE[key] = icon_obj
        return icon_obj

    with open(path, 'rb') as f:
        svg_data = f.read()

    svg_text = svg_data.decode('utf-8')
    svg_text = svg_text.replace('currentColor', color)
    svg_bytes = QByteArray(svg_text.encode('utf-8'))

    renderer = QSvgRenderer(svg_bytes)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()

    # Если SVG монохромный — перекрасим через маску
    if color != '#212529':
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
