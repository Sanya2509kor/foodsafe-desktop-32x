# ui/login_window.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton,
)

import settings
import local_db
from api_client import ApiClient
from ui.styles import current_qss
from ui.workers import SyncWorker


class LoginWindow(QDialog):
    def __init__(self):
        super().__init__()
        self.api = None
        self.user_data = None
        self.offline_mode = False
        self.config = settings.load_config()
        self._sync_worker = None
        self._sync_client = None
        local_db.init_db()
        self._build_ui()

    def _build_ui(self):
        self.setWindowTitle('FoodSafe — Подключение')
        self.setMinimumWidth(520)
        self.setStyleSheet(current_qss())

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(30, 30, 30, 30)

        title = QLabel('FoodSafe')
        title.setProperty('class', 'title')
        layout.addWidget(title)

        subtitle = QLabel(
            'Введите API-ключ из личного кабинета на сайте. '
            'Данные будут загружены один раз и сохранены локально.'
        )
        subtitle.setProperty('class', 'subtitle')
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        layout.addSpacing(8)

        layout.addWidget(QLabel('Адрес сервера'))
        self.url_input = QLineEdit(self.config['api_url'])
        layout.addWidget(self.url_input)

        layout.addWidget(QLabel('API-ключ'))
        self.key_input = QLineEdit(self.config['api_key'])
        self.key_input.setPlaceholderText('Вставьте ключ, скопированный на сайте')
        layout.addWidget(self.key_input)

        self.status = QLabel('')
        self.status.setWordWrap(True)
        self.status.setStyleSheet('color: #0d6efd; font-size: 12px;')
        layout.addWidget(self.status)

        buttons = QHBoxLayout()

        paste_btn = QPushButton('Вставить из буфера')
        paste_btn.setProperty('class', 'secondary')
        paste_btn.clicked.connect(self._paste_from_clipboard)
        buttons.addWidget(paste_btn)

        # Кнопка "Продолжить оффлайн" — только если есть сохранённые данные
        has_local = bool(local_db.get_establishments())
        if has_local:
            offline_btn = QPushButton('Продолжить оффлайн')
            offline_btn.setProperty('class', 'secondary')
            offline_btn.clicked.connect(self._continue_offline)
            buttons.addWidget(offline_btn)

        buttons.addStretch()

        self.connect_btn = QPushButton('Подключиться и синхронизировать')
        self.connect_btn.clicked.connect(self._connect)
        buttons.addWidget(self.connect_btn)

        layout.addLayout(buttons)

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
        self.status.setStyleSheet('color: #0d6efd; font-size: 12px;')
        self.status.setText(text)

    def _set_error(self, text):
        self.status.setStyleSheet('color: #dc3545; font-size: 12px;')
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
