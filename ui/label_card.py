# ui/label_card.py
from PyQt5.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy
)
from PyQt5.QtCore import Qt, pyqtSignal, QSize, QTimer
from PyQt5.QtGui import QColor

import settings
from ui.icons import icon, pixmap
from ui.styles import get_palette


def _contrast_text(hex_color: str) -> str:
    """Тёмный или белый текст для фона заданного цвета (по яркости)."""
    try:
        col = QColor(hex_color)
        if not col.isValid():
            return '#ffffff'

        def lin(v):
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

        lum = (0.2126 * lin(col.redF())
               + 0.7152 * lin(col.greenF())
               + 0.0722 * lin(col.blueF()))
        return '#111827' if lum > 0.42 else '#ffffff'
    except Exception:
        return '#ffffff'


class LabelCard(QFrame):
    print_requested = pyqtSignal(dict)  # передаём данные метки
    add_to_cart_requested = pyqtSignal(dict)

    def __init__(self, label, scale=None, dark=None, min_width=None,
                 minimal=None):
        super().__init__()
        self.label = label
        self.setFrameShape(QFrame.StyledPanel)
        self.setProperty('class', 'card')
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumWidth(min_width or 200)
        if scale is None or dark is None:
            cfg = settings.load_config()
            if scale is None:
                scale = settings.get_ui_scale(cfg)
            if dark is None:
                dark = cfg.get('theme', 'light') == 'dark'
        self._scale = scale
        self._dark = dark
        # На максимальном размере оставляем только название и кнопки —
        # так карточка читается легче при плохом зрении.
        if minimal is None:
            minimal = scale >= 1.5 - 1e-6
        self._minimal = bool(minimal)
        self._colors = get_palette('dark' if dark else 'light')
        self._build()

    def _px(self, value):
        return int(round(value * self._scale))

    def _add_meta(self, layout, icon_name, text, tooltip=None, wrap=False):
        if not text:
            return
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(self._px(7))

        ic = QLabel()
        ic.setPixmap(pixmap(icon_name, self._colors['text_dim'], self._px(15)))
        ic.setFixedSize(self._px(16), self._px(16))
        ic.setAlignment(Qt.AlignCenter)
        row.addWidget(ic, 0, Qt.AlignTop)

        tx = QLabel(str(text))
        tx.setProperty('class', 'card-meta')
        tx.setWordWrap(wrap)
        if tooltip or len(str(text)) > 28:
            tx.setToolTip(str(tooltip or text))
        row.addWidget(tx, 1, Qt.AlignTop)
        layout.addLayout(row)

    def _build(self):
        px = self._px
        minimal = self._minimal
        layout = QVBoxLayout(self)
        if minimal:
            layout.setContentsMargins(px(16), px(14), px(16), px(14))
            layout.setSpacing(px(10))
        else:
            layout.setContentsMargins(px(14), px(12), px(14), px(12))
            layout.setSpacing(px(6))

        # Название
        name = QLabel(self.label['name'])
        name.setProperty('class', 'card-title')
        if minimal:
            name.setStyleSheet(
                f"font-size: {px(22)}px; font-weight: 700; "
                f"color: {self._colors['text']};"
            )
        name.setWordWrap(True)
        name.setToolTip(self.label['name'])
        name.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(name)

        if not minimal:
            # Категория
            cat = self.label.get('category')
            if cat:
                bg = cat.get('color') or '#64748b'
                badge = QLabel(cat['name'])
                badge.setProperty('class', 'card-badge')
                badge.setStyleSheet(
                    f"background-color: {bg}; "
                    f"color: {_contrast_text(bg)}; "
                    f"padding: {px(3)}px {px(10)}px; "
                    f"border-radius: {px(10)}px;"
                )
                badge.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
                layout.addWidget(badge)

            layout.addSpacing(px(2))

            # Мета
            self._add_meta(layout, 'thermometer',
                           self.label.get('storage_temperature') or '—')
            self._add_meta(layout, 'clock',
                           self.label.get('storage_period_text') or '—')
            if self.label.get('marked_by'):
                self._add_meta(layout, 'user', self.label['marked_by'],
                               wrap=True)

        layout.addStretch(1)

        # Кнопки
        btn_row = QHBoxLayout()
        btn_row.setSpacing(px(10) if minimal else px(8))

        btn_h = px(52) if minimal else px(46)
        print_icon = px(21) if minimal else px(18)
        print_btn = QPushButton(' Печать')
        print_btn.setIcon(icon('printer', '#ffffff', print_icon))
        print_btn.setIconSize(QSize(print_icon, print_icon))
        print_btn.setProperty('class', 'success')
        print_btn.setMinimumHeight(btn_h)
        print_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        print_btn.setCursor(Qt.PointingHandCursor)
        print_btn.setToolTip('Напечатать этикетку')
        print_btn.clicked.connect(lambda: self.print_requested.emit(self.label))
        btn_row.addWidget(print_btn, 1)

        cart_icon = px(22) if minimal else px(19)
        self._cart_icon_normal = icon(
            'shopping-cart', self._colors['text'], cart_icon)
        self._cart_icon_done = icon(
            'check', self._colors['success'], cart_icon)
        self._cart_btn = QPushButton()
        self._cart_btn.setIcon(self._cart_icon_normal)
        self._cart_btn.setIconSize(QSize(cart_icon, cart_icon))
        self._cart_btn.setProperty('class', 'secondary')
        self._cart_btn.setToolTip('Добавить в корзину')
        self._cart_btn.setFixedWidth(px(60) if minimal else px(50))
        self._cart_btn.setMinimumHeight(btn_h)
        self._cart_btn.setCursor(Qt.PointingHandCursor)
        self._cart_btn.clicked.connect(self._on_cart_clicked)
        btn_row.addWidget(self._cart_btn)

        self._cart_timer = None

        layout.addLayout(btn_row)

    def _on_cart_clicked(self):
        self.add_to_cart_requested.emit(self.label)
        self._cart_btn.setIcon(self._cart_icon_done)
        if self._cart_timer is None:
            self._cart_timer = QTimer(self)
            self._cart_timer.setSingleShot(True)
            self._cart_timer.setInterval(900)
            self._cart_timer.timeout.connect(self._restore_cart_icon)
        self._cart_timer.start()

    def _restore_cart_icon(self):
        self._cart_btn.setIcon(self._cart_icon_normal)
