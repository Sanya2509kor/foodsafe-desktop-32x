# ui/workers.py
"""Фоновые задачи: сеть и печать не блокируют GUI-поток."""
import os

from PyQt5.QtCore import QThread, pyqtSignal

from api_client import ApiError
from sync import sync_all, sync_cart_for_establishment, SyncCancelled
from printer import print_batch_tspl
from updater import check_for_update


class UpdateCheckWorker(QThread):
    checked = pyqtSignal(object)   # dict с информацией о релизе
    failed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

    def run(self):
        try:
            self.checked.emit(check_for_update())
        except Exception as e:
            self.failed.emit(str(e))


class SyncWorker(QThread):
    progress = pyqtSignal(str)
    finished_ok = pyqtSignal(list)   # список ошибок по разделам
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, api, with_cart=False, parent=None):
        super().__init__(parent)
        self.api = api
        self.with_cart = with_cart
        self._cancel_requested = False

    def cancel(self):
        self._cancel_requested = True

    def run(self):
        try:
            errors = sync_all(
                self.api,
                status_cb=self.progress.emit,
                with_cart=self.with_cart,
                should_cancel=lambda: self._cancel_requested,
            )
            self.finished_ok.emit(errors)
        except SyncCancelled:
            self.cancelled.emit()
        except ApiError as e:
            self.failed.emit(str(e))
        except Exception as e:
            self.failed.emit(f'Непредвиденная ошибка: {e}')


class CartSyncWorker(QThread):
    finished_ok = pyqtSignal(int)
    failed = pyqtSignal(str)

    def __init__(self, api, establishment_id, parent=None):
        super().__init__(parent)
        self.api = api
        self.establishment_id = establishment_id

    def run(self):
        try:
            count = sync_cart_for_establishment(self.api, self.establishment_id)
            self.finished_ok.emit(count)
        except ApiError as e:
            self.failed.emit(str(e))
        except Exception as e:
            self.failed.emit(str(e))


class PrintBatchWorker(QThread):
    finished_ok = pyqtSignal()
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, printer_name, image_paths, size_key, delay_ms, parent=None):
        super().__init__(parent)
        self.printer_name = printer_name
        self.image_paths = list(image_paths)
        self.size_key = size_key
        self.delay_ms = delay_ms
        self._cancel_requested = False

    def cancel(self):
        self._cancel_requested = True

    def run(self):
        try:
            print_batch_tspl(
                self.printer_name, self.image_paths,
                size_key=self.size_key,
                delay_ms=self.delay_ms,
                should_cancel=lambda: self._cancel_requested,
            )
            if self._cancel_requested:
                self.cancelled.emit()
            else:
                self.finished_ok.emit()
        except Exception as e:
            self.failed.emit(str(e))
        finally:
            for path in self.image_paths:
                try:
                    os.remove(path)
                except OSError:
                    pass
