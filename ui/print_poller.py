# ui/print_poller.py
from PyQt5.QtCore import QRunnable, QObject, pyqtSignal, pyqtSlot

from api_client import ApiClient, ApiError


class PollSignals(QObject):
    """Сигналы для передачи результата в GUI-поток."""
    finished = pyqtSignal(list)     # список заданий
    error = pyqtSignal(str)         # сообщение об ошибке


class PollRunnable(QRunnable):
    """
    Фоновая задача: получить pending-задания с сервера.
    Результат передаётся через сигналы в GUI-поток.
    """
    def __init__(self, api: ApiClient, establishment_id: int):
        super().__init__()
        self.api = api
        self.establishment_id = establishment_id
        self.signals = PollSignals()
        self.setAutoDelete(True)

    @pyqtSlot()
    def run(self):
        try:
            data = self.api.print_pending_fast(self.establishment_id)
            jobs = data.get('jobs', [])
            self.signals.finished.emit(jobs)
        except ApiError as e:
            self.signals.error.emit(str(e))
        except Exception as e:
            self.signals.error.emit(f'Unexpected: {e}')


class CompleteSignals(QObject):
    """Сигнал о результате отчёта print_complete."""
    done = pyqtSignal(int, bool)    # job_id, успех


class CompleteRunnable(QRunnable):
    """
    Фоновая отправка статуса задания печати на сервер.
    Ретраи внутри ApiClient, GUI при этом не блокируется.
    """
    def __init__(self, api: ApiClient, job_id: int, status: str, error: str = ''):
        super().__init__()
        self.api = api
        self.job_id = job_id
        self.status = status
        self.error = error
        self.signals = CompleteSignals()
        self.setAutoDelete(True)

    @pyqtSlot()
    def run(self):
        ok = False
        try:
            self.api.print_complete(self.job_id, self.status, self.error)
            ok = True
        except Exception:
            ok = False
        self.signals.done.emit(self.job_id, ok)
