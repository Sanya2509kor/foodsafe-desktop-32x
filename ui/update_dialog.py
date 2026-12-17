# ui/update_dialog.py
import shutil

from PyQt5.QtCore import Qt, QUrl, QSize
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser,
    QProgressBar,
)

import settings
from version import APP_VERSION
from updater import (
    is_self_update_supported, select_update_asset, launch_update_installer,
)
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette
from ui.workers import UpdateInstallWorker


class UpdateDialog(QDialog):
    """Окно с информацией о новой версии и автоматической установкой."""

    def __init__(self, parent, info: dict, install_supported=None):
        super().__init__(parent)
        self.info = info
        self.ignored = False
        self.update_ready = False
        self._worker = None
        self._installing = False
        self._cancel_requested = False
        self._close_after_cancel = False

        version = info.get('version') or info.get('tag') or '?'
        c = current_palette()
        self._colors = c
        scale = settings.get_ui_scale(settings.load_config())

        def px(v):
            return int(round(v * scale))

        if install_supported is None:
            install_supported = is_self_update_supported()
        self._asset = select_update_asset(info)
        self._can_install = bool(install_supported and self._asset)

        self.setWindowTitle('Доступно обновление')
        self.setStyleSheet(current_qss())
        self.setMinimumWidth(px(560))
        self.resize(px(600), px(520))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(24), px(24), px(24), px(24))
        layout.setSpacing(px(10))

        head = QHBoxLayout()
        head.setSpacing(px(10))
        ic = QLabel()
        ic.setPixmap(pixmap('download', c['accent_text'], px(24)))
        ic.setFixedSize(px(24), px(24))
        head.addWidget(ic)
        title = QLabel(f'Доступна версия {version}')
        title.setProperty('class', 'title')
        title.setWordWrap(True)
        head.addWidget(title, 1)
        layout.addLayout(head)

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
        try:
            browser.setMarkdown(notes)
        except Exception:
            browser.setPlainText(notes)
        browser.setOpenExternalLinks(False)
        browser.setMinimumHeight(px(150))
        layout.addWidget(browser, 1)

        # Скрытая область прогресса загрузки/установки
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel('')
        self.status_label.setProperty('class', 'hint')
        self.status_label.setWordWrap(True)
        self.status_label.setVisible(False)
        layout.addWidget(self.status_label)

        # Ссылка для ручной загрузки (если автоустановка недоступна)
        download_url = info.get('url') or ''
        preferred = None
        for asset in info.get('assets') or []:
            name = (asset.get('name') or '').lower()
            if (name.endswith('.exe') or name.endswith('.zip')) and not name.endswith('.sha256'):
                preferred = asset
                break
        if self._asset and self._asset.get('url'):
            preferred = self._asset
        if preferred and preferred.get('url'):
            download_url = preferred['url']
            manual_text = ' Скачать обновление'
            manual_icon = 'download'
        else:
            manual_text = ' Открыть на GitHub'
            manual_icon = 'external-link'

        if self._can_install:
            hint_text = (
                'Приложение скачает обновление, закроется, установит новую '
                'версию и запустится снова. Данные и настройки сохранятся.'
            )
        else:
            hint_text = (
                'Скачайте новую версию, закройте приложение и замените файлы '
                'программы (данные и настройки в папке data сохранятся).'
            )
        self.hint_label = QLabel(hint_text)
        self.hint_label.setProperty('class', 'hint')
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.hint_label)

        btns = QHBoxLayout()
        btns.setSpacing(px(8))
        self.skip_btn = QPushButton('Пропустить версию')
        self.skip_btn.setProperty('class', 'secondary')
        self.skip_btn.setCursor(Qt.PointingHandCursor)
        self.skip_btn.setMinimumHeight(px(44))
        self.skip_btn.setToolTip('Больше не предлагать автоматически эту версию')
        self.skip_btn.clicked.connect(self._skip)
        btns.addWidget(self.skip_btn)

        btns.addStretch()

        self.later_btn = QPushButton('Позже')
        self.later_btn.setProperty('class', 'secondary')
        self.later_btn.setCursor(Qt.PointingHandCursor)
        self.later_btn.setMinimumHeight(px(44))
        self.later_btn.setMinimumWidth(px(100))
        self.later_btn.clicked.connect(self._on_later)
        btns.addWidget(self.later_btn)

        self.action_btn = QPushButton(
            ' Обновить сейчас' if self._can_install else manual_text)
        self.action_btn.setProperty('class', 'success')
        self.action_btn.setIcon(icon(
            'download' if self._can_install else manual_icon,
            '#ffffff', px(18)))
        self.action_btn.setIconSize(QSize(px(18), px(18)))
        self.action_btn.setCursor(Qt.PointingHandCursor)
        self.action_btn.setMinimumHeight(px(44))
        self.action_btn.clicked.connect(self._on_action)
        self._manual_icon_spec = (manual_icon, manual_text, px(18))
        self._px = px
        btns.addWidget(self.action_btn)

        layout.addLayout(btns)
        self._download_url = download_url

    # ---------- Кнопки ----------

    def _on_action(self):
        if self._can_install:
            self._start_install()
        else:
            self._open_url(self._download_url)

    def _on_later(self):
        if self._installing:
            self._cancel_requested = True
            self._cancel_download()
            self._close_after_cancel = False
        else:
            self.reject()

    def _skip(self):
        if self._installing:
            return
        self.ignored = True
        self.accept()

    def _open_url(self, url):
        if url:
            QDesktopServices.openUrl(QUrl(url))
        self.accept()

    # ---------- Автоматическая установка ----------

    def _start_install(self):
        if self._installing:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        self._installing = True
        self._cancel_requested = False
        self._close_after_cancel = False

        self.skip_btn.setVisible(False)
        self.later_btn.setText('Отмена')
        self.later_btn.setEnabled(True)
        self.action_btn.setEnabled(False)
        self.action_btn.setText(' Загрузка…')
        self.hint_label.setVisible(False)
        self.status_label.setStyleSheet('')
        self.status_label.setText('Подготовка обновления…')
        self.status_label.setVisible(True)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setVisible(True)

        worker = UpdateInstallWorker(self.info, parent=self)
        self._worker = worker
        worker.progress.connect(self._on_progress)
        worker.status.connect(self._on_status)
        worker.ready.connect(self._on_ready)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)
        worker.finished.connect(self._on_worker_finished)
        worker.start()

    def _on_worker_finished(self):
        worker = self.sender()
        if self._worker is worker:
            self._worker = None
        if worker is not None:
            worker.deleteLater()

    def _on_progress(self, done, total):
        if not self._installing or self._cancel_requested:
            return
        if total > 0:
            percent = max(0, min(100, int(done * 100 / total)))
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(percent)
            self.status_label.setText(
                f'Скачивание обновления… {done / 1048576:.1f} / '
                f'{total / 1048576:.1f} МБ ({percent}%)')
        else:
            self.progress_bar.setRange(0, 0)
            self.status_label.setText(
                f'Скачивание обновления… {done / 1048576:.1f} МБ')

    def _on_status(self, text):
        if not self._installing or self._cancel_requested:
            return
        self.status_label.setText(text)
        if 'Распаковка' in text:
            self.progress_bar.setRange(0, 0)

    def _reset_install_widgets(self):
        self._installing = False
        self.progress_bar.setVisible(False)
        self.skip_btn.setVisible(True)
        self.later_btn.setText('Позже')
        self.later_btn.setEnabled(True)
        self.action_btn.setEnabled(True)
        self.action_btn.setIcon(icon('download', '#ffffff', self._px(18)))
        self.action_btn.setText(' Обновить сейчас')

    def _finish_cancel(self):
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.wait(1000)
        self._reset_install_widgets()
        self.status_label.setStyleSheet('')
        self.status_label.setText('Загрузка обновления отменена.')
        self.status_label.setVisible(True)
        self.hint_label.setVisible(True)
        self._cancel_requested = False
        if self._close_after_cancel:
            self._close_after_cancel = False
            QDialog.reject(self)

    def _on_ready(self, work_dir, source_dir):
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.wait(3000)
        if self._cancel_requested:
            shutil.rmtree(work_dir, ignore_errors=True)
            self._finish_cancel()
            return

        self.status_label.setStyleSheet('')
        self.status_label.setText('Установка обновления…')
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        try:
            launch_update_installer(work_dir, source_dir)
        except Exception as e:
            shutil.rmtree(work_dir, ignore_errors=True)
            self._on_failed(str(e))
            return

        self._installing = False
        self.update_ready = True
        self.accept()

    def _on_failed(self, message):
        if self._close_after_cancel:
            self._finish_cancel()
            return
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.wait(1000)
        self._reset_install_widgets()
        self._cancel_requested = False
        self.hint_label.setVisible(True)
        self.status_label.setStyleSheet(
            f"color: {self._colors['danger_text']};")
        self.status_label.setText(f'Не удалось установить обновление: {message}')
        self.status_label.setVisible(True)
        self.action_btn.setText(' Повторить обновление')

    def _on_cancelled(self):
        self._finish_cancel()

    def _cancel_download(self):
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.cancel()
            self.later_btn.setEnabled(False)
            self.action_btn.setEnabled(False)
            self.status_label.setStyleSheet('')
            self.status_label.setText('Отмена загрузки…')
            self.status_label.setVisible(True)
        else:
            self._finish_cancel()

    # ---------- Закрытие окна ----------

    def reject(self):
        if self._installing:
            self._close_after_cancel = True
            self._cancel_requested = True
            self._cancel_download()
            return
        super().reject()

    def closeEvent(self, event):
        if self._installing:
            self._close_after_cancel = True
            self._cancel_requested = True
            self._cancel_download()
            event.ignore()
            return
        super().closeEvent(event)
