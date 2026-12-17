# ui/login_window.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton,
)
from PyQt5.QtCore import Qt, QSize

import settings
import local_db
from api_client import ApiClient
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette
from ui.workers import SyncWorker


class LoginWindow(QDialog):
    def __init__(self):
        super().__init__()
        self.api = None
        self.user_data = None
        self.offline_mode = False
        self.config = settings.load_config()
        self._colors = current_palette()
        self._scale = settings.get_ui_scale(self.config)
        self._sync_worker = None
        self._sync_client = None
        local_db.init_db()
        self._build_ui()

    def _px(self, value):
        return int(round(value * self._scale))

    def _build_ui(self):
        c = self._colors
        px = self._px
        self.setWindowTitle('FoodSafe — Подключение')
        self.setMinimumWidth(px(520))
        self.resize(px(560), px(560))
        self.setStyleSheet(current_qss())

        layout = QVBoxLayout(self)
        layout.setSpacing(px(12))
        layout.setContentsMargins(px(28), px(28), px(28), px(28))

        header = QHBoxLayout()
        header.setSpacing(px(10))
        logo = QLabel()
        logo.setPixmap(pixmap('logo', c['accent_text'], px(36)))
        logo.setFixedSize(px(36), px(36))
        header.addWidget(logo)
        title = QLabel('FoodSafe')
        title.setProperty('class', 'title')
        header.addWidget(title, 1)
        layout.addLayout(header)

        subtitle = QLabel(
            'Введите API-ключ из личного кабинета на сайте. '
            'Данные будут загружены один раз и сохранены локально.'
        )
        subtitle.setProperty('class', 'subtitle')
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        layout.addSpacing(px(8))

        url_label = QLabel('Адрес сервера')
        url_label.setProperty('class', 'field-label')
        layout.addWidget(url_label)
        self.url_input = QLineEdit(self.config['api_url'])
        self.url_input.setMinimumHeight(px(42))
        layout.addWidget(self.url_input)

        key_label = QLabel('API-ключ')
        key_label.setProperty('class', 'field-label')
        layout.addWidget(key_label)
        self.key_input = QLineEdit(self.config['api_key'])
        self.key_input.setPlaceholderText('Вставьте ключ, скопированный на сайте')
        self.key_input.setMinimumHeight(px(42))
        layout.addWidget(self.key_input)

        self.status = QLabel('')
        self.status.setWordWrap(True)
        self._set_status('')
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.setSpacing(px(8))

        paste_btn = QPushButton('Вставить из буфера')
        paste_btn.setProperty('class', 'secondary')
        paste_btn.setCursor(Qt.PointingHandCursor)
        paste_btn.setMinimumHeight(px(44))
        paste_btn.clicked.connect(self._paste_from_clipboard)
        buttons.addWidget(paste_btn)

        # Кнопка "Продолжить оффлайн" — только если есть сохранённые данные
        has_local = bool(local_db.get_establishments())
        if has_local:
            offline_btn = QPushButton('Продолжить офлайн')
            offline_btn.setProperty('class', 'secondary')
            offline_btn.setCursor(Qt.PointingHandCursor)
            offline_btn.setMinimumHeight(px(44))
            offline_btn.clicked.connect(self._continue_offline)
            buttons.addWidget(offline_btn)

        buttons.addStretch()
        layout.addLayout(buttons)

        self.connect_btn = QPushButton(' Подключиться и синхронизировать')
        self.connect_btn.setIcon(icon('check', '#ffffff', px(18)))
        self.connect_btn.setIconSize(QSize(px(18), px(18)))
        self.connect_btn.setCursor(Qt.PointingHandCursor)
        self.connect_btn.setMinimumHeight(px(46))
        self.connect_btn.clicked.connect(self._connect)
        layout.addWidget(self.connect_btn)

        # Если есть сохранённые данные, покажем последнюю синхронизацию
        if has_local:
            last = local_db.last_sync() or 'никогда'
            info = QLabel(f'Локальные данные от: {last}')
            info.setProperty('class', 'hint')
            layout.addWidget(info)

        self.key_input.returnPressed.connect(self._connect)

    def _paste_from_clipboard(self):
        from PyQt5.QtWidgets import QApplication
        cb = QApplication.clipboard()
        self.key_input.setText(cb.text().strip())

    def _continue_offline(self):
        self.offline_mode = True
        self.accept()

    def _set_status(self, text):
        c = self._colors
        self.status.setStyleSheet(
            f"color: {c['accent_text']}; font-size: {self._px(13)}px;")
        self.status.setText(text)

    def _set_error(self, text):
        c = self._colors
        self.status.setStyleSheet(
            f"color: {c['danger_text']}; font-size: {self._px(13)}px;")
        self.status.setText(text)

    def _connect(self):
        url = self.url_input.text().strip()
        key = self.key_input.text().strip()
        if not url or not key:
            self._set_error('Заполните оба поля')
            return

        if self._sync_worker is not None and self._sync_worker.isRunning():
            return

        self.connect_btn.setEnabled(False)
        self._set_status('Подключение…')

        client = ApiClient(url, key)
        self._sync_client = client
        self._pending_url = url
        self._pending_key = key

        worker = SyncWorker(client, parent=self)
        self._sync_worker = worker
        worker.progress.connect(self._set_status)
        worker.finished_ok.connect(self._on_sync_ok)
        worker.failed.connect(self._on_sync_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_sync_ok(self, errors):
        self._sync_worker = None
        self.config['api_url'] = self._pending_url
        self.config['api_key'] = self._pending_key
        settings.save_config(self.config)
        self.api = self._sync_client
        self.accept()

    def _on_sync_failed(self, msg):
        self._sync_worker = None
        self._set_error(f'Ошибка синхронизации: {msg}')
        self.connect_btn.setEnabled(True)

    def reject(self):
        if self._sync_worker is not None and self._sync_worker.isRunning():
            self._sync_worker.cancel()
            self._sync_worker.wait(2000)
            self._sync_worker = None
        super().reject()
