# ui/label_card.py
from PyQt5.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy
)
from PyQt5.QtCore import Qt, pyqtSignal, QSize

import settings
from ui.icons import icon


class LabelCard(QFrame):
    print_requested = pyqtSignal(dict)  # передаём данные метки
    add_to_cart_requested = pyqtSignal(dict)

    def __init__(self, label, scale=None, dark=None):
        super().__init__()
        self.label = label
        self.setFrameShape(QFrame.StyledPanel)
        self.setProperty('class', 'card')
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.setMinimumWidth(200)
        self.setMaximumWidth(320)
        if scale is None or dark is None:
            cfg = settings.load_config()
            if scale is None:
                scale = settings.get_ui_scale(cfg)
            if dark is None:
                dark = cfg.get('theme', 'light') == 'dark'
        self._scale = scale
        self._dark = dark
        self._build()

    def _px(self, value):
        return int(round(value * self._scale))

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        # Название
        name = QLabel(self.label['name'])
        name.setProperty('class', 'card-title')
        name.setWordWrap(True)
        name.setMaximumHeight(self._px(48))
        name.setToolTip(self.label['name'])
        layout.addWidget(name)

        # Категория
        cat = self.label.get('category')
        if cat:
            badge = QLabel(cat['name'])
            badge.setProperty('class', 'card-badge')
            badge.setStyleSheet(
                f"background-color: {cat.get('color') or '#6c757d'}; "
                f"color: white; "
                f"padding: {self._px(3)}px {self._px(10)}px; "
                f"border-radius: {self._px(8)}px;"
            )
            badge.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            layout.addWidget(badge)

        # Мета
        temp = QLabel(f"🌡 {self.label.get('storage_temperature', '-')}")
        temp.setProperty('class', 'card-meta')
        layout.addWidget(temp)

        period = QLabel(f"⏱ {self.label.get('storage_period_text', '-')}")
        period.setProperty('class', 'card-meta')
        layout.addWidget(period)

        if self.label.get('marked_by'):
            who = QLabel(f"👤 {self.label['marked_by']}")
            who.setProperty('class', 'card-meta')
            layout.addWidget(who)

        layout.addStretch()

        # Кнопки
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        print_btn = QPushButton(' Печать')
        print_btn.setIcon(icon('printer'))
        print_btn.setIconSize(QSize(18, 18))
        print_btn.setProperty('class', 'success')
        print_btn.setMinimumHeight(self._px(42))
        print_btn.clicked.connect(lambda: self.print_requested.emit(self.label))
        btn_row.addWidget(print_btn, 1)

        icon_color = '#e6e8eb' if self._dark else '#212529'
        cart_btn = QPushButton()
        cart_btn.setIcon(icon('shopping-cart', icon_color, 18))
        cart_btn.setIconSize(QSize(18, 18))
        cart_btn.setProperty('class', 'secondary')
        cart_btn.setToolTip('В корзину')
        cart_btn.setFixedWidth(self._px(48))
        cart_btn.setMinimumHeight(self._px(42))
        cart_btn.clicked.connect(lambda: self.add_to_cart_requested.emit(self.label))
        btn_row.addWidget(cart_btn)

        layout.addLayout(btn_row)
