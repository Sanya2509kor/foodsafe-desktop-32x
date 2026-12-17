# ui/update_dialog.py
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser,
)

from version import APP_VERSION
from ui.styles import current_qss


class UpdateDialog(QDialog):
    """Окно с информацией о новой версии на GitHub."""

    def __init__(self, parent, info: dict):
        super().__init__(parent)
        self.info = info
        self.ignored = False

        version = info.get('version') or info.get('tag') or '?'
        self.setWindowTitle('Доступно обновление')
        self.setStyleSheet(current_qss())
        self.setMinimumWidth(520)
        self.resize(580, 480)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        title = QLabel(f'🆕 Доступна версия {version}')
        title.setProperty('class', 'title')
        title.setWordWrap(True)
        layout.addWidget(title)

        sub = QLabel(f'Установлена версия {APP_VERSION}')
        sub.setProperty('class', 'subtitle')
        layout.addWidget(sub)

        meta_parts = []
        if info.get('name') and info['name'] != info.get('tag'):
            meta_parts.append(info['name'])
        published = (info.get('published_at') or '')[:10]
        if published:
            meta_parts.append(f'опубликовано {published}')
        if meta_parts:
            meta = QLabel(' • '.join(meta_parts))
            meta.setProperty('class', 'hint')
            meta.setWordWrap(True)
            layout.addWidget(meta)

        notes = (info.get('notes') or '').strip()
        if not notes:
            notes = 'Описание изменений не указано.'
        browser = QTextBrowser()
        browser.setPlainText(notes)
        browser.setOpenExternalLinks(False)
        browser.setMinimumHeight(160)
        layout.addWidget(browser, 1)

        # Выбираем подходящий файл для скачивания, если он прикреплён к релизу
        download_url = info.get('url') or ''
        preferred = None
        for asset in info.get('assets') or []:
            name = (asset.get('name') or '').lower()
            if name.endswith('.exe') or name.endswith('.zip'):
                preferred = asset
                break
        if preferred and preferred.get('url'):
            download_url = preferred['url']
            open_text = '⬇  Скачать обновление'
        else:
            open_text = '🌐  Открыть на GitHub'

        hint = QLabel(
            'Скачайте новую версию, закройте приложение и замените файлы '
            'программы (данные и настройки в папке data сохранятся).'
        )
        hint.setProperty('class', 'hint')
        hint.setWordWrap(True)
        layout.addWidget(hint)

        btns = QHBoxLayout()
        skip_btn = QPushButton('Пропустить версию')
        skip_btn.setProperty('class', 'secondary')
        skip_btn.setToolTip('Больше не предлагать автоматически эту версию')
        skip_btn.clicked.connect(self._skip)
        btns.addWidget(skip_btn)

        btns.addStretch()

        later_btn = QPushButton('Позже')
        later_btn.setProperty('class', 'secondary')
        later_btn.clicked.connect(self.reject)
        btns.addWidget(later_btn)

        open_btn = QPushButton(open_text)
        open_btn.setProperty('class', 'success')
        open_btn.clicked.connect(lambda: self._open_url(download_url))
        btns.addWidget(open_btn)

        layout.addLayout(btns)

    def _open_url(self, url):
        if url:
            QDesktopServices.openUrl(QUrl(url))
        self.accept()

    def _skip(self):
        self.ignored = True
        self.accept()
