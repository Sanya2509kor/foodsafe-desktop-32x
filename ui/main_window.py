import logging
import os
import tempfile
import time
from collections import deque
from datetime import datetime, timedelta
from typing import Optional

from PyQt5.QtCore import Qt, QTimer, QSize, QThreadPool
from PyQt5.QtGui import QIcon, QKeySequence
from PyQt5.QtWidgets import (
    QLineEdit, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QPushButton, QListWidget, QListWidgetItem,
    QScrollArea, QFrame, QMessageBox, QGridLayout, QSizePolicy,
    QProgressDialog, QSystemTrayIcon, QMenu, QAction, QStyle,
    QApplication, QShortcut
)

import settings
import local_db
from api_client import ApiClient, ApiError
from printer import get_default_printer, print_image_tspl
from ui.styles import build_qss
from ui.label_card import LabelCard
from ui.cart_window import CartWindow
from ui.create_label_dialog import CreateLabelDialog
from label_renderer import render_label_pixmap
from label_sizes import get_size
from label_templates import get_label_template
from version import APP_VERSION
from ui.icons import icon
from ui.workers import (
    SyncWorker, CartSyncWorker, PrintBatchWorker, UpdateCheckWorker,
)
from ui.print_poller import PollRunnable, CompleteRunnable
from ui.update_dialog import UpdateDialog

log = logging.getLogger(__name__)


def _save_pixmap_temp(pm) -> str:
    """Сохраняет QPixmap во временный PNG с уникальным именем."""
    fd, path = tempfile.mkstemp(prefix='foodsafe_', suffix='.png')
    os.close(fd)
    pm.save(path, 'PNG')
    return path


class MainWindow(QMainWindow):
    SCALE_VALUES = settings.SCALE_VALUES
    SCALE_CYCLE = ['normal', 'large', 'xlarge']

    def __init__(self, api: Optional[ApiClient], offline: bool = False):
        super().__init__()
        self.api = api
        self.offline = offline
        self.config = settings.load_config()
        self.current_est = None
        self.categories = []
        self.labels = []
        self.selected_category = 'all'
        self.search_text = ''
        self._last_cols = None

        self._thread_pool = QThreadPool.globalInstance()
        self._poll_in_progress = False
        self._poll_task = None
        self._poll_fail_count = 0
        self._next_poll_at = 0.0

        self._sync_worker = None
        self._sync_dialog = None
        self._sync_in_progress = False
        self._cart_sync_worker = None
        self._print_batch_worker = None
        self._update_worker = None

        self._remote_job_queue = deque()
        self._remote_job_processing = False
        self._done_job_ids = set()
        self._done_job_order = deque()
        self._complete_tasks = set()

        # Таймер debounce для поиска
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(250)
        self._search_timer.timeout.connect(self._apply_search)

        # Таймер debounce перерисовки сетки при изменении размера окна
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(150)
        self._resize_timer.timeout.connect(self._on_resize_debounce)

        # Таймер автосинхронизации
        self._auto_sync_timer = QTimer(self)
        self._auto_sync_timer.timeout.connect(lambda: self._sync(silent=True))

        self._build_ui()
        self._apply_theme()
        self._init_tray()

        title = 'FoodSafe — Маркировки'
        if offline:
            title += ' (оффлайн)'
        self.setWindowTitle(title)
        self.resize(1280, 800)

        # Таймер опроса заданий удалённой печати
        self._print_timer = QTimer(self)
        self._print_timer.setInterval(3000)
        self._print_timer.timeout.connect(self._poll_print_jobs)
        self._print_timer.start()

        # Клиент можно создать без сетевого запроса — проверка ключа произойдёт при запросе
        if not self.api:
            self._get_api_client()

        self._load_establishments()
        self._update_remote_label()
        self._setup_auto_sync()

        # Проверяем подписку
        if not self._check_subscription():
            self._set_blocked_ui()

        # Проверка обновлений в фоне после запуска
        QTimer.singleShot(1500, self._maybe_auto_check_updates)

    # ---------- UI ----------

    def _build_ui(self):
        central = QWidget()
        central.setObjectName('centralWidget')
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ============ ВЕРХНЯЯ ПАНЕЛЬ — СТРОКА 1 ============
        top = QFrame()
        top.setObjectName('topbar')
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(10, 6, 10, 6)
        top_layout.setSpacing(6)

        brand = QLabel(' FoodSafe')
        brand.setPixmap(icon('tag', '#0d6efd', 22).pixmap(22, 22))
        brand.setObjectName('brand')
        top_layout.addWidget(brand)

        # --- Заведение ---
        top_layout.addWidget(QLabel('Заведение'))
        self.est_combo = QComboBox()
        self.est_combo.setMinimumWidth(140)
        self.est_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.est_combo.currentIndexChanged.connect(self._on_establishment_changed)
        top_layout.addWidget(self.est_combo)

        # --- Сотрудник ---
        top_layout.addWidget(QLabel('Сотрудник'))
        self.emp_combo = QComboBox()
        self.emp_combo.setMinimumWidth(120)
        self.emp_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.emp_combo.currentIndexChanged.connect(self._on_employee_changed)
        top_layout.addWidget(self.emp_combo)

        # Кнопки-иконки
        self.toggle_cats_btn = QPushButton()
        self.toggle_cats_btn.setIcon(icon('menu'))
        self.toggle_cats_btn.setProperty('class', 'icon-btn')
        self.toggle_cats_btn.setCheckable(True)
        self.toggle_cats_btn.setChecked(True)
        self.toggle_cats_btn.setToolTip('Скрыть/показать категории')
        self.toggle_cats_btn.clicked.connect(self._toggle_categories)
        top_layout.addWidget(self.toggle_cats_btn)

        theme_btn = QPushButton()
        theme_btn.setIcon(icon('sun'))
        theme_btn.setProperty('class', 'icon-btn')
        theme_btn.setToolTip('Тема')
        theme_btn.clicked.connect(self._toggle_theme)
        top_layout.addWidget(theme_btn)

        scale_btn = QPushButton('A+')
        scale_btn.setProperty('class', 'icon-btn')
        scale_btn.setToolTip('Размер интерфейса')
        scale_btn.clicked.connect(self._toggle_scale)
        top_layout.addWidget(scale_btn)

        # Кнопка «Ещё» — меню с остальными действиями
        self.more_btn = QPushButton()
        self.more_btn.setIcon(icon('more'))
        self.more_btn.setProperty('class', 'icon-btn')
        self.more_btn.setToolTip('Ещё')
        self.more_btn.clicked.connect(self._show_more_menu)
        top_layout.addWidget(self.more_btn)

        root.addWidget(top)

        # ============ ВЕРХНЯЯ ПАНЕЛЬ — СТРОКА 2 ============
        top2 = QFrame()
        top2.setObjectName('topbar2')
        top2_layout = QHBoxLayout(top2)
        top2_layout.setContentsMargins(10, 6, 10, 6)
        top2_layout.setSpacing(6)

        search_icon = QLabel('🔍')
        top2_layout.addWidget(search_icon)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText('Поиск...')
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        top2_layout.addWidget(self.search_input, 1)

        # Главные действия — компактно
        self.sync_btn = QPushButton(' Синхронизация')
        self.sync_btn.setIcon(icon('refresh', color='#ffffff', size=20))
        self.sync_btn.setIconSize(QSize(20, 20))
        self.sync_btn.setProperty('class', 'secondary')
        self.sync_btn.setToolTip('Синхронизация')
        self.sync_btn.clicked.connect(self._sync)
        top2_layout.addWidget(self.sync_btn)

        self.create_btn = QPushButton('➕')
        self.create_btn.setProperty('class', 'success')
        self.create_btn.setToolTip('Создать маркировку')
        self.create_btn.clicked.connect(self._create_label)
        top2_layout.addWidget(self.create_btn)

        self.cart_btn = QPushButton('🛒')
        self.cart_btn.setProperty('class', 'secondary')
        self.cart_btn.setToolTip('Корзина')
        self.cart_btn.clicked.connect(self._open_cart)
        top2_layout.addWidget(self.cart_btn)

        root.addWidget(top2)

        self.warn_banner = QLabel('')
        self.warn_banner.setAlignment(Qt.AlignCenter)
        self.warn_banner.setStyleSheet(
            'background: #fff3cd; color: #856404; '
            'padding: 8px 16px; font-weight: 600; '
            'border-bottom: 1px solid #ffc107;'
        )
        self.warn_banner.setVisible(False)
        root.addWidget(self.warn_banner)

        # ============ ОСНОВНАЯ ЧАСТЬ ============
        body = QHBoxLayout()
        body.setContentsMargins(16, 16, 16, 16)
        body.setSpacing(14)

        # Левая колонка — категории
        left = QFrame()
        left.setObjectName('sidebar')
        left.setFixedWidth(240)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(6)
        self.left_panel = left

        cat_title = QLabel('Категории')
        cat_title.setStyleSheet('font-weight: 700; padding: 4px 6px;')
        left_layout.addWidget(cat_title)

        self.cat_list = QListWidget()
        self.cat_list.itemClicked.connect(self._on_category_clicked)
        left_layout.addWidget(self.cat_list)

        body.addWidget(left)

        # Правая часть — карточки
        right = QScrollArea()
        right.setWidgetResizable(True)

        self.grid_container = QWidget()
        self.grid_container.setObjectName('centralWidget')
        self.grid = QGridLayout(self.grid_container)
        self.grid.setSpacing(12)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setAlignment(Qt.AlignTop)
        right.setWidget(self.grid_container)

        body.addWidget(right, 1)

        body_widget = QWidget()
        body_widget.setObjectName('centralWidget')
        body_widget.setLayout(body)
        root.addWidget(body_widget, 1)

        # Статусбар
        self.status_label = QLabel('')
        self.statusBar().addWidget(self.status_label)

        self.sync_label = QLabel('')
        self.sync_label.setProperty('class', 'hint')
        self.statusBar().addPermanentWidget(self.sync_label)
        self._update_sync_label()

        self.remote_label = QLabel('')
        self.remote_label.setProperty('class', 'hint')
        self.statusBar().addPermanentWidget(self.remote_label)

        # Настройки
        visible = self.config.get('categories_visible', True)
        self.toggle_cats_btn.setChecked(visible)
        self.left_panel.setVisible(visible)

        # Хоткеи
        QShortcut(QKeySequence('Ctrl+F'), self, activated=self.search_input.setFocus)
        QShortcut(QKeySequence('Escape'), self.search_input, activated=self.search_input.clear)
        QShortcut(QKeySequence('Ctrl+B'), self, activated=self.toggle_cats_btn.toggle)
        QShortcut(QKeySequence('Ctrl+W'), self, activated=self.hide)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_resize_timer'):
            self._resize_timer.start()

    def _on_resize_debounce(self):
        if self._columns_for_width(self.width()) != self._last_cols:
            self._render_labels()

    def _update_remote_label(self):
        if not self.config.get('remote_print_enabled', True):
            self.remote_label.setText('🖨  Приём с сайта: выкл')
            return
        if self.offline or not self.api:
            self.remote_label.setText('🖨  Приём с сайта: нет связи')
        else:
            self.remote_label.setText('🖨  Приём с сайта: вкл')

    # ---------- Данные ----------

    def _is_current_blocked(self):
        return bool(self.current_est) and int(self.current_est.get('is_paid') or 0) != 1

    def _can_modify(self):
        return bool(self.current_est) and not self._is_current_blocked()

    def _apply_est_state(self):
        """Включает/выключает действия в зависимости от статуса подписки."""
        active = self._can_modify()
        for w in (self.create_btn, self.cart_btn, self.search_input,
                  self.emp_combo, self.toggle_cats_btn):
            if w is not None:
                w.setEnabled(active)

    def _load_establishments(self, select_id=None):
        """Заполняет combo заведений и загружает выбранное."""
        self.est_combo.blockSignals(True)
        self.est_combo.clear()
        for est in local_db.get_establishments():
            self.est_combo.addItem(est['name'], userData=est['id'])

        if self.est_combo.count() > 0:
            idx = self.est_combo.findData(select_id) if select_id is not None else -1
            if idx < 0:
                idx = 0
            self.est_combo.setCurrentIndex(idx)
        self.est_combo.blockSignals(False)

        if self.est_combo.count() > 0:
            self._load_establishment(self.est_combo.currentData())
        else:
            self.current_est = None
            self.categories = []
            self.labels = []
            self._render_categories()
            self._clear_grid()
            self._apply_est_state()
            self._update_warn_banner()
            self._update_cart_counter()

    def _clear_grid(self):
        while self.grid.count():
            child = self.grid.takeAt(0)
            w = child.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _show_blocked_placeholder(self):
        self._clear_grid()
        blocked = QLabel(
            '🔒  Заведение заблокировано.\n'
            'Продлите подписку на сайте и нажмите «Синхронизация»\n'
            'или выберите другое заведение.'
        )
        blocked.setAlignment(Qt.AlignCenter)
        blocked.setProperty('class', 'blocked-placeholder')
        self.grid.addWidget(blocked, 0, 0)

    def _on_establishment_changed(self, idx):
        est_id = self.est_combo.itemData(idx)
        if est_id:
            self._load_establishment(est_id)

    def _load_establishment(self, est_id):
        """Загружает данные конкретного заведения."""
        self.current_est = next(
            (e for e in local_db.get_establishments() if e['id'] == est_id),
            None
        )
        if not self.current_est:
            return

        # --- Проверка подписки именно этого заведения ---
        if self._is_current_blocked():
            self.categories = []
            self.labels = []
            self.selected_category = 'all'
            self.emp_combo.blockSignals(True)
            self.emp_combo.clear()
            self.emp_combo.addItem('— не выбрано —', userData=None)
            self.emp_combo.blockSignals(False)
            self._render_categories()
            self._show_blocked_placeholder()
            self._update_cart_counter()
            self._update_warn_banner()
            self._apply_est_state()
            return

        # Категории и метки
        self.categories = [
            c for c in local_db.get_categories(est_id)
            if int(c.get('is_active') or 0) == 1
        ]
        self.labels = local_db.get_labels(est_id)
        self.selected_category = 'all'

        # Сотрудники
        self._load_employees(est_id)

        self._render_categories()
        self._render_labels()
        self._update_cart_counter()
        self._update_warn_banner()
        self._apply_est_state()

    def _load_employees(self, est_id):
        """Заполняет combo сотрудников и восстанавливает сохранённый выбор."""
        employees = local_db.get_employees(est_id)
        employees = [e for e in employees if int(e.get('is_active') or 0) == 1]

        self.emp_combo.blockSignals(True)
        self.emp_combo.clear()

        # Пункт «не выбрано» — печатается имя владельца
        self.emp_combo.addItem('— не выбрано —', userData=None)

        for emp in employees:
            label = emp['name']
            if emp.get('position'):
                label += f" ({emp['position']})"
            self.emp_combo.addItem(label, userData=emp['id'])

        saved_id = settings.get_selected_employee(est_id)
        if saved_id is not None:
            found = False
            for i in range(self.emp_combo.count()):
                if self.emp_combo.itemData(i) == saved_id:
                    self.emp_combo.setCurrentIndex(i)
                    found = True
                    break
            if not found:
                self.emp_combo.setCurrentIndex(0)
                settings.set_selected_employee(est_id, None)
        else:
            self.emp_combo.setCurrentIndex(0)

        self.emp_combo.blockSignals(False)

    def _on_employee_changed(self, idx):
        if not self.current_est:
            return
        emp_id = self.emp_combo.itemData(idx)
        settings.set_selected_employee(self.current_est['id'], emp_id)

        if emp_id is None:
            self.status_label.setText('Сотрудник не выбран')
        else:
            name = self.emp_combo.currentText()
            self.status_label.setText(f'Сотрудник: {name}')

    def _current_employee_name(self):
        """Возвращает имя выбранного сотрудника или None."""
        if not self.current_est:
            return None
        emp_id = self.emp_combo.currentData()
        if not emp_id:
            return None
        emp = local_db.get_employee(emp_id)
        return emp['name'] if emp else None

    def _render_categories(self):
        self.cat_list.setUpdatesEnabled(False)
        try:
            self.cat_list.clear()

            all_item = QListWidgetItem(f"Все ({len(self.labels)})")
            all_item.setData(Qt.UserRole, 'all')
            self.cat_list.addItem(all_item)

            uncat = [l for l in self.labels if not l.get('category_id')]
            uncat_item = QListWidgetItem(f"Без категории ({len(uncat)})")
            uncat_item.setData(Qt.UserRole, 'uncategorized')
            self.cat_list.addItem(uncat_item)

            for c in self.categories:
                count = len([
                    l for l in self.labels
                    if l.get('category_id') == c['id']
                ])
                item = QListWidgetItem(f"{c['name']} ({count})")
                item.setData(Qt.UserRole, c['id'])
                self.cat_list.addItem(item)

            # Восстановить выбранную категорию (если она ещё существует)
            row = 0
            for i in range(self.cat_list.count()):
                if self.cat_list.item(i).data(Qt.UserRole) == self.selected_category:
                    row = i
                    break
            else:
                self.selected_category = 'all'
            self.cat_list.setCurrentRow(row)
        finally:
            self.cat_list.setUpdatesEnabled(True)

    def _on_category_clicked(self, item):
        self.selected_category = item.data(Qt.UserRole)
        self._render_labels()

    def _columns_for_width(self, width):
        if width < 1000:
            return 2
        if width < 1300:
            return 3
        if width < 1700:
            return 4
        return 5

    def _render_labels(self):
        self.grid_container.setUpdatesEnabled(False)
        try:
            self._clear_grid()

            # Фильтр по категории
            if self.selected_category == 'all':
                filtered = self.labels
            elif self.selected_category == 'uncategorized':
                filtered = [l for l in self.labels if not l.get('category_id')]
            else:
                filtered = [l for l in self.labels
                            if l.get('category_id') == self.selected_category]

            # Фильтр по поиску
            if self.search_text:
                filtered = [l for l in filtered
                            if self.search_text in (l.get('name') or '').lower()]

            cols = self._columns_for_width(self.width())
            self._last_cols = cols

            if not filtered:
                text = ('Ничего не найдено по запросу' if self.search_text
                        else 'Маркировок нет. Создайте их на сайте и синхронизируйте.')
                empty = QLabel(text)
                empty.setProperty('class', 'empty')
                empty.setAlignment(Qt.AlignCenter)
                self.grid.addWidget(empty, 0, 0)
                return
            scale = settings.get_ui_scale(self.config)
            dark = self.config.get('theme', 'light') == 'dark'
            for i, label in enumerate(filtered):
                card = LabelCard(label, scale=scale, dark=dark)
                card.print_requested.connect(self._print_label)
                card.add_to_cart_requested.connect(self._add_to_cart)
                self.grid.addWidget(card, i // cols, i % cols)
        finally:
            self.grid_container.setUpdatesEnabled(True)

    # ---------- Синхронизация ----------

    def _update_sync_label(self):
        last = local_db.last_sync() or 'никогда'
        self.sync_label.setText(f'Синхр.: {last}')

    def _setup_auto_sync(self):
        minutes = int(self.config.get('auto_sync_minutes', 0) or 0)
        if minutes > 0:
            self._auto_sync_timer.setInterval(minutes * 60 * 1000)
            if not self._auto_sync_timer.isActive():
                self._auto_sync_timer.start()
        else:
            self._auto_sync_timer.stop()

    def _sync(self, silent=False):
        """Синхронизация в фоновом потоке (GUI не блокируется)."""
        if self._sync_in_progress:
            if not silent:
                self.status_label.setText('Синхронизация уже выполняется…')
            return

        api = self._get_api_client()
        if api is None:
            if not silent:
                QMessageBox.warning(
                    self, 'Нет данных для синхронизации',
                    'Введите ключ на экране входа'
                )
            return

        prev_id = self.current_est['id'] if self.current_est else None
        self._sync_in_progress = True

        worker = SyncWorker(api, parent=self)
        self._sync_worker = worker
        dlg = None
        if not silent:
            dlg = QProgressDialog('Синхронизация...', 'Отмена', 0, 0, self)
            dlg.setWindowTitle('Синхронизация')
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumWidth(400)
            dlg.setAutoClose(False)
            dlg.setAutoReset(False)
            dlg.canceled.connect(worker.cancel)
            worker.progress.connect(dlg.setLabelText)
            dlg.show()
        else:
            worker.progress.connect(self.status_label.setText)

        self._sync_dialog = dlg
        worker.finished_ok.connect(
            lambda errors, pid=prev_id, s=silent: self._on_sync_finished(errors, pid, s))
        worker.failed.connect(
            lambda msg, s=silent: self._on_sync_failed(msg, s))
        worker.cancelled.connect(
            lambda s=silent: self._on_sync_cancelled(s))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _close_sync_dialog(self):
        if self._sync_dialog is not None:
            self._sync_dialog.close()
            self._sync_dialog.deleteLater()
            self._sync_dialog = None

    def _on_sync_finished(self, errors, prev_id, silent):
        self._close_sync_dialog()
        self._sync_in_progress = False

        if self.api:
            self.offline = False
        self._update_sync_label()
        self._load_establishments(select_id=prev_id)
        self._update_remote_label()

        # Перепроверяем подписку
        if not self._check_subscription(show_dialog=not silent):
            self._set_blocked_ui()
        else:
            self._apply_est_state()

        if silent:
            if errors:
                self.status_label.setText(f'⚠ Синхронизация с ошибками: {errors[0]}')
            else:
                self.status_label.setText(
                    f'✅ Синхронизация: {local_db.last_sync()}')
            return

        if errors:
            QMessageBox.warning(
                self, 'Синхронизация завершена с ошибками',
                'Не удалось обновить:\n' + '\n'.join(errors[:10])
            )
        else:
            QMessageBox.information(
                self, 'Готово',
                f'Данные обновлены. Последняя синхронизация: {local_db.last_sync()}'
            )

    def _on_sync_failed(self, msg, silent):
        self._close_sync_dialog()
        self._sync_in_progress = False
        self.offline = True
        self._update_remote_label()
        if silent:
            self.status_label.setText(f'⚠ Синхронизация не удалась: {msg}')
        else:
            QMessageBox.warning(self, 'Ошибка синхронизации', msg)

    def _on_sync_cancelled(self, silent):
        self._close_sync_dialog()
        self._sync_in_progress = False
        if not silent:
            self.status_label.setText('Синхронизация отменена')

    # ---------- Печать ----------

    def _print_label(self, label):
        if not self.current_est:
            return
        printer = self.config.get('printer_name') or get_default_printer()
        if not printer:
            QMessageBox.warning(self, 'Принтер не выбран',
                                'Выберите принтер в настройках')
            return
        size_key = settings.get_label_size_key()
        data = self._build_label_data(label, self._current_employee_name())
        template = get_label_template(self.config, size_key)
        pm = render_label_pixmap(data, size_key=size_key, template=template)
        tmp = _save_pixmap_temp(pm)
        try:
            print_image_tspl(printer, tmp, size_key=size_key)
            local_db.log_print(label.get('id'), label['name'], printer)
            self.status_label.setText(f"✅ Напечатано: {label['name']}")
        except Exception as e:
            QMessageBox.warning(self, 'Ошибка печати', str(e))
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass

    def _open_cart(self):
        if not self.current_est:
            return
        if self._is_current_blocked():
            QMessageBox.warning(self, 'Заведение заблокировано',
                                'Продлите подписку, чтобы работать с корзиной')
            return
        items = local_db.get_cart(self.current_est['id'])
        total = sum(i['quantity'] for i in items)
        cart_data = {
            'items': items,
            'total_count': total,
            'unique_count': len(items),
        }
        dlg = CartWindow(
            self,
            cart_data,
            self.current_est,
            print_callback=self._print_label,
            print_batch_callback=self._print_batch,
            sync_callback=self._sync_cart,
        )
        dlg.exec_()
        self._update_cart_counter()

    def _print_batch(self, labels):
        if not labels:
            return
        if self._print_batch_worker is not None and self._print_batch_worker.isRunning():
            QMessageBox.information(self, 'Печать', 'Печать уже выполняется, подождите')
            return
        printer = self.config.get('printer_name') or get_default_printer()
        if not printer:
            QMessageBox.warning(self, 'Принтер не выбран',
                                'Выберите принтер в настройках')
            return

        size_key = settings.get_label_size_key()
        employee_name = self._current_employee_name()
        template = get_label_template(self.config, size_key)

        image_paths = []
        try:
            for label in labels:
                data = self._build_label_data(label, employee_name)
                pm = render_label_pixmap(data, size_key=size_key,
                                         template=template)
                image_paths.append(_save_pixmap_temp(pm))
        except Exception as e:
            for path in image_paths:
                try:
                    os.remove(path)
                except OSError:
                    pass
            QMessageBox.warning(self, 'Ошибка печати', str(e))
            return

        delay_ms = int(self.config.get('print_delay_ms', 300))
        count = len(labels)
        worker = PrintBatchWorker(printer, image_paths, size_key, delay_ms, parent=self)
        self._print_batch_worker = worker
        self.status_label.setText(f'Печать: {count} этикеток…')

        worker.finished_ok.connect(
            lambda: self._on_print_batch_finished(count, printer))
        worker.failed.connect(self._on_print_batch_failed)
        worker.cancelled.connect(self._on_print_batch_cancelled)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_print_batch_finished(self, count, printer):
        local_db.log_print(None, f'{count} labels', printer)
        self.status_label.setText(f'✅ Напечатано {count} этикеток')
        self._print_batch_worker = None

    def _on_print_batch_failed(self, msg):
        QMessageBox.warning(self, 'Ошибка печати', msg)
        self.status_label.setText(f'❌ Ошибка печати: {msg}')
        self._print_batch_worker = None

    def _on_print_batch_cancelled(self):
        self.status_label.setText('Печать отменена')
        self._print_batch_worker = None

    # ---------- Поиск ----------

    def _on_search_changed(self, text):
        self.search_text = text.strip().lower()
        self._search_timer.start()

    def _apply_search(self):
        self._render_labels()

    # ---------- Прочее ----------

    def _toggle_categories(self):
        visible = self.toggle_cats_btn.isChecked()
        self.left_panel.setVisible(visible)
        self.config['categories_visible'] = visible
        settings.save_config(self.config)

    # ---------- Трей ----------

    def _init_tray(self):
        from paths import icon_file
        icon_path = icon_file()
        if icon_path.exists():
            tray_icon = QIcon(str(icon_path))
        else:
            tray_icon = self.style().standardIcon(QStyle.SP_ComputerIcon)

        self.tray = QSystemTrayIcon(tray_icon, self)
        self.tray.setToolTip('FoodSafe — маркировки')

        menu = QMenu()

        theme_action = QAction('Переключить тему', self)
        theme_action.triggered.connect(self._toggle_theme)
        menu.addAction(theme_action)

        show_action = QAction('Развернуть', self)
        show_action.triggered.connect(self._show_from_tray)
        menu.addAction(show_action)

        sync_action = QAction('Синхронизация', self)
        sync_action.triggered.connect(self._sync)
        menu.addAction(sync_action)

        update_action = QAction('Проверить обновления', self)
        update_action.triggered.connect(lambda: self._check_updates(manual=True))
        menu.addAction(update_action)

        menu.addSeparator()

        quit_action = QAction('Выход', self)
        quit_action.triggered.connect(self._quit_app)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)

        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

        self.tray_hint_shown = False

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self._show_from_tray()

    def _show_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self):
        if self._sync_worker is not None and self._sync_worker.isRunning():
            self._sync_worker.cancel()
            self._sync_worker.wait(2000)
        if (self._print_batch_worker is not None
                and self._print_batch_worker.isRunning()):
            self._print_batch_worker.cancel()
            self._print_batch_worker.wait(2000)
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.wait(1500)
        self.tray.hide()
        QApplication.instance().quit()

    def closeEvent(self, event):
        """Сворачиваем в трей вместо закрытия."""
        if self.tray.isVisible():
            event.ignore()
            self.hide()
            if not self.tray_hint_shown:
                self.tray.showMessage(
                    'FoodSafe',
                    'Приложение свёрнуто в трей. Двойной клик — развернуть.',
                    QSystemTrayIcon.Information,
                    3000
                )
                self.tray_hint_shown = True
        else:
            event.accept()

    # ---------- Тема / масштаб ----------

    def _apply_theme(self):
        theme = self.config.get('theme', 'light')
        scale = settings.get_ui_scale(self.config)
        self.setStyleSheet(build_qss(theme, scale))

    def _toggle_theme(self):
        self.config['theme'] = (
            'dark' if self.config.get('theme', 'light') == 'light' else 'light'
        )
        settings.save_config(self.config)
        self._apply_theme()
        self._refresh_cards_after_style()

    def _refresh_cards_after_style(self):
        if self.current_est and not self._is_current_blocked():
            self._render_labels()

    def _toggle_scale(self):
        current = self.config.get('ui_scale', 'normal')
        idx = self.SCALE_CYCLE.index(current) if current in self.SCALE_CYCLE else 0
        new = self.SCALE_CYCLE[(idx + 1) % len(self.SCALE_CYCLE)]
        self.config['ui_scale'] = new
        settings.save_config(self.config)
        self._apply_theme()
        self._refresh_cards_after_style()
        labels = {'normal': 'обычный', 'large': 'крупный', 'xlarge': 'очень крупный'}
        self.status_label.setText(f'Размер интерфейса: {labels[new]}')

    # ---------- Создание маркировки ----------

    def _create_label(self):
        """Открывает диалог создания маркировки и отправляет на сервер."""
        if not self.current_est:
            QMessageBox.warning(self, 'Нет заведения',
                                'Сначала выберите заведение')
            return
        if self._is_current_blocked():
            QMessageBox.warning(self, 'Заведение заблокировано',
                                'Продлите подписку, чтобы создавать маркировки')
            return

        api = self._require_api()
        if api is None:
            return

        categories = local_db.get_categories(self.current_est['id'])
        employees = local_db.get_employees(self.current_est['id'])
        current_emp_id = self.emp_combo.currentData()

        dlg = CreateLabelDialog(
            self,
            establishment=self.current_est,
            categories=categories,
            employees=employees,
            current_employee_id=current_emp_id,
        )
        if dlg.exec_() != CreateLabelDialog.Accepted:
            return

        data = dlg.result_data

        try:
            result = api.label_create(
                establishment_id=self.current_est['id'],
                name=data['name'],
                storage_duration=data['storage_duration'],
                duration_unit=data['duration_unit'],
                storage_temperature=data['storage_temperature'],
                category_id=data['category_id'],
                employee_id=data['employee_id'],
            )
        except ApiError as e:
            QMessageBox.critical(self, 'Ошибка создания', str(e))
            return

        self.offline = False
        self._update_remote_label()
        server_label = result['label']
        self._insert_label_locally(server_label)
        self.status_label.setText(f"✅ Создано: {server_label['name']}")

    def _insert_label_locally(self, server_label):
        local_db.insert_label(self.current_est['id'], server_label)
        self.labels = local_db.get_labels(self.current_est['id'])
        self._render_categories()
        self._render_labels()

    # ---------- Корзина ----------

    def _add_to_cart(self, label):
        if not self.current_est or self._is_current_blocked():
            return
        local_db.cart_add(self.current_est['id'], label)
        self._update_cart_counter()
        self.status_label.setText(f"🛒 Добавлено: {label['name']}")

    def _update_cart_counter(self):
        if not self.current_est:
            self.cart_btn.setText('🛒')
            return

        count = local_db.cart_count(self.current_est['id'])
        if count > 0:
            self.cart_btn.setText(f'🛒 {count}')
        else:
            self.cart_btn.setText('🛒')

    def _sync_cart(self, on_finished=None):
        """Асинхронно синхронизирует корзину текущего заведения с сервером."""
        if not self.current_est:
            if on_finished:
                on_finished(False, 0)
            return
        if self._cart_sync_worker is not None and self._cart_sync_worker.isRunning():
            if on_finished:
                on_finished(False, 0)
            return

        api = self._get_api_client()
        if api is None:
            QMessageBox.warning(self, 'Нет подключения',
                                'Введите API-ключ на экране входа')
            if on_finished:
                on_finished(False, 0)
            return

        est_id = self.current_est['id']
        worker = CartSyncWorker(api, est_id, parent=self)
        self._cart_sync_worker = worker
        worker.finished_ok.connect(
            lambda count, eid=est_id: self._on_cart_synced(eid, count, on_finished))
        worker.failed.connect(
            lambda msg, eid=est_id: self._on_cart_sync_failed(eid, msg, on_finished))
        worker.finished.connect(worker.deleteLater)
        self.status_label.setText('Синхронизация корзины…')
        worker.start()

    def _on_cart_synced(self, est_id, count, on_finished):
        self._cart_sync_worker = None
        self.offline = False
        self._update_remote_label()
        if self.current_est and self.current_est['id'] == est_id:
            self._update_cart_counter()
            self.status_label.setText(
                f'🛒 Корзина синхронизирована: {count} позиций')
        if on_finished:
            on_finished(True, count)

    def _on_cart_sync_failed(self, est_id, msg, on_finished):
        self._cart_sync_worker = None
        QMessageBox.warning(self, 'Ошибка синхронизации корзины', msg)
        if on_finished:
            on_finished(False, 0)

    # ---------- Данные для печати ----------

    def _build_label_data(self, label, employee_name=None):
        """Собирает dict для рендера/печати с подстановкой времени."""
        marked_by = employee_name or label.get('marked_by', '')

        now = datetime.now()
        minutes = (now.minute // 15) * 15
        print_time = now.replace(minute=minutes, second=0, microsecond=0)

        duration = label.get('storage_duration') or 0
        unit = label.get('duration_unit') or 'hours'
        if unit == 'hours':
            expiration = print_time + timedelta(hours=duration)
        else:
            expiration = print_time + timedelta(days=duration)

        return {
            'name': label['name'],
            'print_time_str': print_time.strftime('%d.%m.%Y %H:%M'),
            'expiration_time_str': expiration.strftime('%d.%m.%Y %H:%M'),
            'storage_temperature': label.get('storage_temperature', ''),
            'storage_period_text': label.get('storage_period_text', ''),
            'marked_by': marked_by,
        }

    # ---------- Настройки / меню ----------

    def _open_settings(self):
        from ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(self, self.config)
        if dlg.exec_() == SettingsDialog.Accepted:
            self.config = settings.load_config()
            self._apply_theme()
            self._refresh_cards_after_style()
            self._update_remote_label()
            self._setup_auto_sync()
            size_key = settings.get_label_size_key()
            size_cfg = get_size(size_key)
            self.status_label.setText(
                f"Настройки сохранены. Принтер: "
                f"{self.config.get('printer_name') or '—'}, "
                f"размер: {size_cfg['name']}, "
                f"пауза: {self.config.get('print_delay_ms', 300)} мс"
            )

    def _show_more_menu(self):
        """Выпадающее меню с дополнительными действиями."""
        menu = QMenu(self)
        can_modify = self._can_modify()

        act_sync = QAction('🔄  Синхронизация', self)
        act_sync.triggered.connect(self._sync)
        menu.addAction(act_sync)

        act_create = QAction('➕  Создать маркировку', self)
        act_create.triggered.connect(self._create_label)
        act_create.setEnabled(can_modify)
        menu.addAction(act_create)

        act_cart = QAction('🛒  Корзина', self)
        act_cart.triggered.connect(self._open_cart)
        act_cart.setEnabled(can_modify)
        menu.addAction(act_cart)

        menu.addSeparator()

        act_employees = QAction('👥  Сотрудники', self)
        act_employees.triggered.connect(self._open_employees)
        act_employees.setEnabled(can_modify)
        menu.addAction(act_employees)

        act_categories = QAction('🏷  Категории', self)
        act_categories.triggered.connect(self._open_categories)
        act_categories.setEnabled(can_modify)
        menu.addAction(act_categories)

        menu.addSeparator()

        act_template = QAction('🎨  Шаблон этикетки', self)
        act_template.triggered.connect(self._open_template_editor)
        menu.addAction(act_template)

        act_updates = QAction('🆕  Проверить обновления', self)
        act_updates.triggered.connect(lambda: self._check_updates(manual=True))
        menu.addAction(act_updates)

        menu.addSeparator()

        act_settings = QAction('⚙  Настройки', self)
        act_settings.triggered.connect(self._open_settings)
        menu.addAction(act_settings)

        pos = self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft())
        menu.exec_(pos)

    # ---------- Шаблон этикетки ----------

    def _open_template_editor(self):
        from ui.label_template_dialog import LabelTemplateDialog
        size_key = self.config.get('label_size') or settings.get_label_size_key()
        dlg = LabelTemplateDialog(
            self, size_key, self.config.get('label_templates') or {})
        if dlg.exec_() == LabelTemplateDialog.Accepted:
            self.config['label_templates'] = dlg.get_templates()
            try:
                settings.save_config(self.config)
            except Exception as e:
                QMessageBox.warning(
                    self, 'Ошибка сохранения',
                    f'Не удалось сохранить шаблон: {e}')
                return
            self.status_label.setText('✅ Шаблон этикетки сохранён')

    # ---------- Проверка обновлений ----------

    def _maybe_auto_check_updates(self):
        if not self.config.get('check_updates_on_start', True):
            return
        try:
            last = float(self.config.get('last_update_check') or 0)
        except (TypeError, ValueError):
            last = 0.0
        if time.time() - last < 24 * 3600:
            return
        self._check_updates(manual=False)

    def _check_updates(self, manual=True):
        if self._update_worker is not None and self._update_worker.isRunning():
            if manual:
                QMessageBox.information(
                    self, 'Обновления', 'Проверка обновлений уже выполняется…')
            return
        worker = UpdateCheckWorker(parent=self)
        self._update_worker = worker
        worker.checked.connect(
            lambda info, m=manual: self._on_update_checked(info, m))
        worker.failed.connect(
            lambda msg, m=manual: self._on_update_failed(msg, m))
        worker.finished.connect(worker.deleteLater)
        if manual:
            self.status_label.setText('Проверка обновлений…')
        worker.start()

    def _save_last_update_check(self):
        try:
            cfg = settings.load_config()
            cfg['last_update_check'] = int(time.time())
            settings.save_config(cfg)
            self.config['last_update_check'] = cfg['last_update_check']
        except Exception as e:
            log.warning('Не удалось сохранить время проверки обновлений: %s', e)

    def _on_update_checked(self, info, manual):
        self._update_worker = None
        self._save_last_update_check()
        if info and info.get('available'):
            version = info.get('version') or info.get('tag') or ''
            ignored = self.config.get('ignored_update_version') or ''
            if manual or version != ignored:
                dlg = UpdateDialog(self, info)
                dlg.exec_()
                if dlg.ignored and version:
                    self.config['ignored_update_version'] = version
                    try:
                        cfg = settings.load_config()
                        cfg['ignored_update_version'] = version
                        settings.save_config(cfg)
                    except Exception as e:
                        log.warning('Не удалось сохранить пропуск версии: %s', e)
        elif manual:
            QMessageBox.information(
                self, 'Обновления',
                f'Установлена последняя версия: {APP_VERSION}')
        if manual and self.status_label.text() == 'Проверка обновлений…':
            self.status_label.setText('')

    def _on_update_failed(self, msg, manual):
        self._update_worker = None
        log.warning('Проверка обновлений не удалась: %s', msg)
        if manual:
            QMessageBox.warning(
                self, 'Обновления',
                f'Не удалось проверить обновления:\n{msg}')
        if self.status_label.text() == 'Проверка обновлений…':
            self.status_label.setText('')

    def _open_employees(self):
        if not self.current_est:
            QMessageBox.warning(self, 'Нет заведения', 'Выберите заведение')
            return
        if self._is_current_blocked():
            return
        api = self._require_api()
        if api is None:
            return
        from ui.employees_dialog import EmployeesDialog
        dlg = EmployeesDialog(self, api, self.current_est)
        dlg.exec_()
        self._load_establishment(self.current_est['id'])

    def _open_categories(self):
        if not self.current_est:
            QMessageBox.warning(self, 'Нет заведения', 'Выберите заведение')
            return
        if self._is_current_blocked():
            return
        api = self._require_api()
        if api is None:
            return
        from ui.categories_dialog import CategoriesDialog
        dlg = CategoriesDialog(self, api, self.current_est)
        dlg.exec_()
        self._load_establishment(self.current_est['id'])

    def _get_api_client(self):
        """Возвращает API-клиент (создаёт из конфига, без сетевых запросов)."""
        if self.api:
            return self.api
        url = self.config.get('api_url')
        key = self.config.get('api_key')
        if not url or not key:
            return None
        self.api = ApiClient(url, key)
        return self.api

    def _require_api(self):
        api = self._get_api_client()
        if api is None:
            QMessageBox.warning(self, 'Нет подключения',
                                'Введите API-ключ на экране входа')
        return api

    # ---------- Подписка ----------

    def _check_subscription(self, show_dialog=True):
        """
        Проверяет оплату заведений. Возвращает True,
        если есть хотя бы одно активное заведение.
        """
        ests = local_db.get_establishments()
        if not ests:
            return True

        active = [e for e in ests if int(e.get('is_paid') or 0) == 1]
        if active:
            return True

        if show_dialog:
            from ui.blocked_dialog import BlockedDialog
            dlg = BlockedDialog(self, ests[0], reason='expired',
                                on_retry=self._sync)
            dlg.exec_()
        return False

    def _set_blocked_ui(self):
        """Оставляет доступными только кнопки синхронизации и настроек."""
        self._apply_est_state()
        self._show_blocked_placeholder()

    def _update_warn_banner(self):
        """Показывает/скрывает баннер о скором окончании подписки."""
        if not self.current_est:
            self.warn_banner.setVisible(False)
            return
        days = self.current_est.get('days_left')
        if days is not None and 0 <= days <= 7:
            self.warn_banner.setText(
                f'⚠ Подписка на «{self.current_est["name"]}» закончится '
                f'через {days} дн. Продлите на сайте.'
            )
            self.warn_banner.setVisible(True)
        else:
            self.warn_banner.setVisible(False)

    # ---------- Удалённая печать с сайта ----------

    def _poll_print_jobs(self):
        """Проверяет очередь заданий на печать (в фоне, с backoff при ошибках)."""
        if not self.config.get('remote_print_enabled', True):
            return
        if not self.current_est or self._is_current_blocked():
            return
        if self._sync_in_progress or self._poll_in_progress:
            return
        if time.monotonic() < self._next_poll_at:
            return

        api = self._get_api_client()
        if api is None:
            return

        self._poll_in_progress = True
        task = PollRunnable(api, self.current_est['id'])
        self._poll_task = task
        task.signals.finished.connect(self._on_poll_finished)
        task.signals.error.connect(self._on_poll_error)
        self._thread_pool.start(task)

    def _on_poll_finished(self, jobs):
        self._poll_in_progress = False
        self._poll_fail_count = 0
        self._next_poll_at = 0.0
        if self.offline:
            self.offline = False
            self._update_remote_label()

        if not jobs:
            return

        for job in jobs:
            job_id = job.get('id')
            if job_id in self._done_job_ids:
                # Уже напечатано, но отчёт не дошёл — повторяем только отчёт
                self._report_print_job(job_id, 'done')
                continue
            self._remote_job_queue.append(job)
        self._process_remote_queue()

    def _on_poll_error(self, error_message):
        self._poll_in_progress = False
        self._poll_fail_count += 1
        delay = min(3 * (2 ** (self._poll_fail_count - 1)), 30)
        self._next_poll_at = time.monotonic() + delay
        if not self.offline:
            self.offline = True
            self._update_remote_label()

    def _process_remote_queue(self):
        if self._remote_job_processing or not self._remote_job_queue:
            return
        self._remote_job_processing = True
        job = self._remote_job_queue.popleft()
        try:
            self._execute_remote_print(job)
        finally:
            self._remote_job_processing = False
            if self._remote_job_queue:
                QTimer.singleShot(0, self._process_remote_queue)

    def _execute_remote_print(self, job):
        """Печатает одну этикетку из задания."""
        job_id = job.get('id')
        payload = job.get('payload') or {}
        printer = self.config.get('printer_name') or get_default_printer()
        if not printer:
            self._report_print_job(job_id, 'error', 'Принтер не выбран')
            self.status_label.setText('❌ Удалённая печать: принтер не выбран')
            return

        tmp = None
        try:
            data = {
                'name': payload.get('name', ''),
                'print_time_str': payload.get('print_time_str', ''),
                'expiration_time_str': payload.get('expiration_time_str', ''),
                'storage_temperature': payload.get('storage_temperature', ''),
                'storage_period_text': payload.get('storage_period_text', ''),
                'marked_by': payload.get('marked_by', ''),
            }

            size_key = settings.get_label_size_key()
            template = get_label_template(self.config, size_key)
            pm = render_label_pixmap(data, size_key=size_key,
                                     template=template)
            tmp = _save_pixmap_temp(pm)

            print_image_tspl(printer, tmp, size_key=size_key)

            self._mark_job_done(job_id)
            self._report_print_job(job_id, 'done')
            self.status_label.setText(
                f"✅ Удалённая печать: {payload.get('name', '')}")

        except Exception as e:
            self._report_print_job(job_id, 'error', str(e))
            self.status_label.setText(f"❌ Ошибка удалённой печати: {e}")
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def _mark_job_done(self, job_id):
        if job_id is None or job_id in self._done_job_ids:
            return
        self._done_job_ids.add(job_id)
        self._done_job_order.append(job_id)
        while len(self._done_job_order) > 500:
            old = self._done_job_order.popleft()
            self._done_job_ids.discard(old)

    def _report_print_job(self, job_id, status, error=''):
        api = self.api
        if not api or job_id is None:
            return
        task = CompleteRunnable(api, job_id, status, error)
        self._complete_tasks.add(task)
        task.signals.done.connect(
            lambda jid, ok, t=task: self._on_complete_done(jid, ok, t))
        self._thread_pool.start(task)

    def _on_complete_done(self, job_id, ok, task):
        # Небольшая задержка перед освобождением ссылки: сигнал приходит из run()
        QTimer.singleShot(100, lambda t=task: self._complete_tasks.discard(t))
        if ok:
            self._done_job_ids.discard(job_id)
