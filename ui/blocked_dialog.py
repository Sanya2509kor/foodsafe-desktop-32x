# ui/blocked_dialog.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout,
)
from PyQt5.QtCore import Qt, QTimer, QSize

import settings
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette


class BlockedDialog(QDialog):
    """
    Модальное окно, если заведение заблокировано.
    Закрыть можно, но приложение останется недоступным.
    """

    def __init__(self, parent, establishment, reason='expired', on_retry=None):
        super().__init__(parent)
        self.est = establishment
        self.reason = reason
        self._on_retry = on_retry
        c = current_palette()
        scale = settings.get_ui_scale(settings.load_config())

        def px(v):
            return int(round(v * scale))

        self.setWindowTitle('Подписка истекла')
        self.setStyleSheet(current_qss())
        self.setMinimumWidth(px(520))
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(32), px(32), px(32), px(32))
        layout.setSpacing(px(16))

        # --- Иконка-замок ---
        lock_ic = QLabel()
        lock_ic.setPixmap(pixmap('lock', c['danger_text'], px(56)))
        lock_ic.setAlignment(Qt.AlignCenter)
        layout.addWidget(lock_ic)

        # --- Заголовок ---
        title = QLabel('Доступ к заведению приостановлен')
        title.setAlignment(Qt.AlignCenter)
        title.setProperty('class', 'blocked-title')
        title.setWordWrap(True)
        layout.addWidget(title)

        # --- Название заведения ---
        name = QLabel(f'Заведение: «{establishment["name"]}»')
        name.setAlignment(Qt.AlignCenter)
        name.setProperty('class', 'blocked-text')
        name.setWordWrap(True)
        layout.addWidget(name)

        # --- Пояснение ---
        if reason == 'expired':
            if establishment.get('paid_until'):
                text = (f'Подписка закончилась '
                        f'{establishment["paid_until"]}.\n'
                        f'Обратитесь к владельцу заведения или '
                        f'продлите подписку на сайте.')
            else:
                text = ('Подписка на это заведение не активна.\n'
                        'Продлите её на сайте.')
        else:
            text = 'Заведение заблокировано.'

        msg = QLabel(text)
        msg.setAlignment(Qt.AlignCenter)
        msg.setProperty('class', 'blocked-text')
        msg.setWordWrap(True)
        layout.addWidget(msg)

        # --- Кнопки ---
        btns = QHBoxLayout()
        btns.addStretch()

        sync_btn = QPushButton(' Проверить ещё раз')
        sync_btn.setProperty('class', 'secondary')
        sync_btn.setIcon(icon('refresh', c['text'], px(18)))
        sync_btn.setIconSize(QSize(px(18), px(18)))
        sync_btn.setCursor(Qt.PointingHandCursor)
        sync_btn.setMinimumHeight(px(44))
        sync_btn.clicked.connect(self._retry)

        btns.addWidget(sync_btn)

        close_btn = QPushButton('Закрыть')
        close_btn.setProperty('class', 'secondary')
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setMinimumHeight(px(44))
        close_btn.setMinimumWidth(px(110))
        close_btn.clicked.connect(self.reject)
        btns.addWidget(close_btn)

        btns.addStretch()
        layout.addLayout(btns)

    def _retry(self):
        self.reject()
        if self._on_retry:
            QTimer.singleShot(0, self._on_retry)