import logging
import os
import tempfile
import time
from collections import deque
from datetime import datetime, timedelta
from typing import Optional

from PyQt5.QtCore import Qt, QTimer, QSize, QThreadPool, QEvent, QRectF, QPoint
from PyQt5.QtGui import QIcon, QKeySequence, QPainter, QColor
from PyQt5.QtWidgets import (
    QLineEdit, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QPushButton, QListWidget, QListWidgetItem,
    QScrollArea, QFrame, QMessageBox, QGridLayout, QSizePolicy,
    QProgressDialog, QSystemTrayIcon, QMenu, QAction, QStyle,
    QApplication, QShortcut, QStyledItemDelegate, QAbstractItemView,
)

import settings
import local_db
from api_client import ApiClient, ApiError
from printer import get_default_printer, print_image_tspl
from ui.styles import build_qss, get_palette
from ui.label_card import LabelCard
from ui.cart_window import CartWindow
from ui.create_label_dialog import CreateLabelDialog
from label_renderer import render_label_pixmap
from label_sizes import get_size
from label_templates import get_label_template
from version import APP_VERSION
from ui.icons import icon, pixmap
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


ROLE_COUNT = Qt.UserRole + 1
ROLE_COLOR = Qt.UserRole + 2
ROLE_NAME = Qt.UserRole + 3


class CategoryDelegate(QStyledItemDelegate):
    """Отрисовка строки категории: цветная точка, название и счётчик."""

    def __init__(self, parent=None, scale=1.0, colors=None):
        super().__init__(parent)
        self.scale = scale
        self.colors = colors or get_palette('light')

    def _px(self, value):
        return int(round(value * self.scale))

    def set_style(self, scale, colors):
        self.scale = scale
        self.colors = colors

    def sizeHint(self, option, index):
        return QSize(self._px(100), self._px(44))

    def paint(self, painter, option, index):
        c = self.colors
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = option.rect.adjusted(
            self._px(2), self._px(2), -self._px(2), -self._px(2))
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)

        if selected:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(c['selected_bg']))
            painter.drawRoundedRect(rect, self._px(9), self._px(9))
            bar = QRectF(rect.left() + self._px(3),
                         rect.top() + self._px(9),
                         self._px(3),
                         rect.height() - self._px(18))
            painter.setBrush(QColor(c['accent']))
            painter.drawRoundedRect(bar, 1.5, 1.5)
        elif hover:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(c['hover_bg']))
            painter.drawRoundedRect(rect, self._px(9), self._px(9))

        key = index.data(Qt.UserRole)
        dot_color = index.data(ROLE_COLOR)
        if not dot_color:
            dot_color = c['accent'] if key == 'all' else c['text_muted']
        r = self._px(4)
        cx = rect.left() + self._px(17)
        cy = rect.center().y()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(dot_color))
        painter.drawEllipse(QRectF(cx - r, cy - r, 2 * r, 2 * r))

        font = painter.font()
        font.setPixelSize(self._px(14))
        font.setBold(selected)
        painter.setFont(font)
        fm = painter.fontMetrics()

        count = index.data(ROLE_COUNT)
        count_text = str(count) if count is not None else ''
        pill_w = fm.horizontalAdvance(count_text) + self._px(14) if count_text else 0
        text_left = rect.left() + self._px(29)
        text_right = rect.right() - self._px(10) - pill_w
        name = index.data(ROLE_NAME) or index.data(Qt.DisplayRole) or ''
        elided = fm.elidedText(str(name), Qt.ElideRight,
                               max(10, text_right - text_left))
        painter.setPen(QColor(c['selected_text'] if selected else c['text']))
        painter.drawText(
            QRectF(text_left, rect.top(), max(10, text_right - text_left), rect.height()),
            Qt.AlignVCenter | Qt.AlignLeft, elided)

        if count_text:
            pill_h = self._px(22)
            pill = QRectF(rect.right() - self._px(10) - pill_w,
                          rect.center().y() - pill_h / 2, pill_w, pill_h)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(c['accent'] if selected else c['surface_alt']))
            painter.drawRoundedRect(pill, pill_h / 2, pill_h / 2)
            font2 = painter.font()
            font2.setPixelSize(self._px(11))
            font2.setBold(True)
            painter.setFont(font2)
            painter.setPen(QColor(c['on_accent'] if selected else c['text_dim']))
            painter.drawText(pill, Qt.AlignCenter, count_text)

        painter.restore()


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
        self._compact = None
        self._grid_cols = 0
        self._cat_entries = []
        self._chip_buttons = {}
        self._search_action = None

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
        self.resize(1280, 800)
        self._apply_theme()
        self._init_tray()
        self._apply_responsive()

        title = 'FoodSafe — Маркировки'
        if offline:
            title += ' (оффлайн)'
        self.setWindowTitle(title)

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

        # ============ ШАПКА ============
        header = QFrame()
        header.setObjectName('header')
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(0)

        # --- Строка 1: бренд, заведение, сотрудник, сервисные кнопки ---
        top = QFrame()
        top.setObjectName('topbar')
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(14, 8, 14, 6)
        top_layout.setSpacing(8)

        self._brand_logo = QLabel()
        self._brand_logo.setFixedSize(30, 30)
        self._brand_logo.setAlignment(Qt.AlignCenter)
        top_layout.addWidget(self._brand_logo)

        self.brand_text = QLabel('FoodSafe')
        self.brand_text.setObjectName('brand')
        top_layout.addWidget(self.brand_text)

        self.est_label = QLabel('Заведение')
        self.est_label.setProperty('class', 'field-label')
        top_layout.addWidget(self.est_label)

        self.est_combo = QComboBox()
        self.est_combo.setMinimumWidth(120)
        self.est_combo.setMaximumWidth(340)
        self.est_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.est_combo.setToolTip('Заведение')
        self.est_combo.currentIndexChanged.connect(self._on_establishment_changed)
        top_layout.addWidget(self.est_combo, 100)

        self.emp_label = QLabel('Сотрудник')
        self.emp_label.setProperty('class', 'field-label')
        top_layout.addWidget(self.emp_label)

        self.emp_combo = QComboBox()
        self.emp_combo.setMinimumWidth(110)
        self.emp_combo.setMaximumWidth(380)
        self.emp_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.emp_combo.setToolTip('Сотрудник')
        self.emp_combo.currentIndexChanged.connect(self._on_employee_changed)
        top_layout.addWidget(self.emp_combo, 100)

        top_layout.addStretch(1)

        self.toggle_cats_btn = QPushButton()
        self.toggle_cats_btn.setProperty('class', 'icon-btn')
        self.toggle_cats_btn.setCheckable(True)
        self.toggle_cats_btn.setChecked(True)
        self.toggle_cats_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_cats_btn.setToolTip('Скрыть/показать категории (Ctrl+B)')
        self.toggle_cats_btn.clicked.connect(self._toggle_categories)
        top_layout.addWidget(self.toggle_cats_btn)

        self.theme_btn = QPushButton()
        self.theme_btn.setProperty('class', 'icon-btn')
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.setToolTip('Переключить тему')
        self.theme_btn.clicked.connect(self._toggle_theme)
        top_layout.addWidget(self.theme_btn)

        self.scale_btn = QPushButton('A+')
        self.scale_btn.setProperty('class', 'icon-btn')
        self.scale_btn.setCursor(Qt.PointingHandCursor)
        self.scale_btn.setToolTip('Размер интерфейса')
        self.scale_btn.clicked.connect(self._toggle_scale)
        top_layout.addWidget(self.scale_btn)

        self.more_btn = QPushButton()
        self.more_btn.setProperty('class', 'icon-btn')
        self.more_btn.setCursor(Qt.PointingHandCursor)
        self.more_btn.setToolTip('Ещё')
        self.more_btn.clicked.connect(self._show_more_menu)
        top_layout.addWidget(self.more_btn)

        header_layout.addWidget(top)

        # --- Строка 2: поиск и основные действия ---
        top2 = QFrame()
        top2.setObjectName('topbar2')
        top2_layout = QHBoxLayout(top2)
        top2_layout.setContentsMargins(14, 0, 14, 10)
        top2_layout.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText('Поиск по названию…')
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_changed)
        self._search_action = self.search_input.addAction(
            icon('search', '#64748b', 18), QLineEdit.LeadingPosition)
        top2_layout.addWidget(self.search_input, 1)

        self.sync_btn = QPushButton('Синхронизация')
        self.sync_btn.setProperty('class', 'secondary')
        self.sync_btn.setIconSize(QSize(18, 18))
        self.sync_btn.setCursor(Qt.PointingHandCursor)
        self.sync_btn.setToolTip('Синхронизировать данные с сайтом')
        self.sync_btn.clicked.connect(self._sync)
        top2_layout.addWidget(self.sync_btn)

        self.create_btn = QPushButton('Создать')
        self.create_btn.setProperty('class', 'success')
        self.create_btn.setIconSize(QSize(18, 18))
        self.create_btn.setCursor(Qt.PointingHandCursor)
        self.create_btn.setToolTip('Создать маркировку')
        self.create_btn.clicked.connect(self._create_label)
        top2_layout.addWidget(self.create_btn)

        self.cart_btn = QPushButton('Корзина')
        self.cart_btn.setProperty('class', 'secondary')
        self.cart_btn.setIconSize(QSize(18, 18))
        self.cart_btn.setCursor(Qt.PointingHandCursor)
        self.cart_btn.setToolTip('Корзина')
        self.cart_btn.clicked.connect(self._open_cart)
        top2_layout.addWidget(self.cart_btn)

        header_layout.addWidget(top2)
        root.addWidget(header)

        self.warn_banner = QLabel('')
        self.warn_banner.setObjectName('warnBanner')
        self.warn_banner.setAlignment(Qt.AlignCenter)
        self.warn_banner.setVisible(False)
        root.addWidget(self.warn_banner)

        # ============ ОСНОВНАЯ ЧАСТЬ ============
        body_widget = QWidget()
        body_widget.setObjectName('centralWidget')
        self.body_layout = QHBoxLayout(body_widget)
        self.body_layout.setContentsMargins(16, 14, 16, 14)
        self.body_layout.setSpacing(14)

        # Левая колонка — категории (широкий экран)
        left = QFrame()
        left.setObjectName('sidebar')
        left.setFixedWidth(248)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 12, 10, 10)
        left_layout.setSpacing(6)
        self.left_panel = left

        cat_title = QLabel('Категории')
        cat_title.setProperty('class', 'sidebar-title')
        cat_title.setContentsMargins(8, 2, 8, 4)
        left_layout.addWidget(cat_title)

        self.cat_list = QListWidget()
        self.cat_list.setObjectName('catList')
        self.cat_list.setMouseTracking(True)
        self.cat_list.setUniformItemSizes(True)
        self.cat_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.cat_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cat_list.setFrameShape(QFrame.NoFrame)
        self.cat_list.itemClicked.connect(self._on_category_clicked)
        self.cat_list.itemActivated.connect(self._on_category_clicked)
        self._cat_delegate = CategoryDelegate(
            self, scale=1.0, colors=get_palette('light'))
        self.cat_list.setItemDelegate(self._cat_delegate)
        left_layout.addWidget(self.cat_list, 1)

        self.body_layout.addWidget(left)

        # Правая часть — чипы категорий, заголовок и карточки
        right_col = QWidget()
        right_col.setObjectName('gridContainer')
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        self.chips_scroll = QScrollArea()
        self.chips_scroll.setObjectName('chipBar')
        self.chips_scroll.setWidgetResizable(True)
        self.chips_scroll.setFrameShape(QFrame.NoFrame)
        self.chips_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chips_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.chips_inner = QWidget()
        self.chips_inner.setObjectName('chipsInner')
        self.chips_layout = QHBoxLayout(self.chips_inner)
        self.chips_layout.setContentsMargins(0, 0, 0, 2)
        self.chips_layout.setSpacing(6)
        self.chips_layout.addStretch(1)
        self.chips_scroll.setWidget(self.chips_inner)
        self.chips_scroll.viewport().installEventFilter(self)
        right_layout.addWidget(self.chips_scroll)

        self.results_label = QLabel('')
        self.results_label.setProperty('class', 'section-title')
        right_layout.addWidget(self.results_label)

        self.right_scroll = QScrollArea()
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setFrameShape(QFrame.NoFrame)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.grid_container = QWidget()
        self.grid_container.setObjectName('gridContainer')
        self.grid = QGridLayout(self.grid_container)
        self.grid.setSpacing(14)
        self.grid.setContentsMargins(0, 0, 4, 4)
        self.grid.setAlignment(Qt.AlignTop)
        self._grid_kind = 'grid'
        self.right_scroll.setWidget(self.grid_container)
        right_layout.addWidget(self.right_scroll, 1)

        self.body_layout.addWidget(right_col, 1)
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
        self._update_remote_label()

        # Хоткеи
        QShortcut(QKeySequence('Ctrl+F'), self, activated=self.search_input.setFocus)
        QShortcut(QKeySequence('Escape'), self.search_input, activated=self.search_input.clear)
        QShortcut(QKeySequence('Ctrl+B'), self, activated=self.toggle_cats_btn.click)
        QShortcut(QKeySequence('Ctrl+W'), self, activated=self.hide)

    # ---------- Адаптивная раскладка ----------

    def _theme(self):
        return 'dark' if self.config.get('theme', 'light') == 'dark' else 'light'

    def _colors(self):
        return get_palette(self._theme())

    def _px(self, value):
        return int(round(value * settings.get_ui_scale(self.config)))

    def _categories_visible(self):
        return bool(self.config.get('categories_visible', True))

    def _layout_metrics(self, width=None):
        """(колонки, доступная ширина, узкий режим, отступ между карточками)."""
        if width is None:
            width = self.width()
        scale = settings.get_ui_scale(self.config)
        compact = width < int(round(1040 * scale))
        margin = 12 if compact else 16
        spacing = 12 if compact else 14
        avail = width - 2 * margin
        if not compact and self._categories_visible():
            avail -= self._px(248) + spacing
        avail = max(self._px(200), avail - 16)
        gap = self._px(14)
        target = 258 * scale
        min_cols = 2 if avail >= self._px(420) else 1
        if scale >= 1.5 - 1e-6:
            # Максимальный размер: карточки шире, на узком экране — в одну
            # колонку, чтобы название и кнопки было легко читать.
            target = 290 * scale
            min_cols = 1
        cols = int(avail // target) if target > 0 else 3
        cols = max(min_cols, min(6, cols))
        return cols, avail, compact, gap

    def _columns_for_width(self, width):
        return self._layout_metrics(width)[0]

    def _is_compact(self, width=None):
        if width is None:
            width = self.width()
        return width < int(round(1040 * settings.get_ui_scale(self.config)))

    def _repolish(self, widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _update_icons(self):
        c = self._colors()
        scale = settings.get_ui_scale(self.config)

        def px(v):
            return int(round(v * scale))

        self._brand_logo.setFixedSize(px(30), px(30))
        self._brand_logo.setPixmap(
            pixmap('logo', c.get('accent_text', c['accent']), px(28)))

        icon_sz = QSize(px(20), px(20))
        self.toggle_cats_btn.setIconSize(icon_sz)
        self.toggle_cats_btn.setIcon(icon('menu', c['text'], px(20)))
        self.theme_btn.setIconSize(icon_sz)
        theme_icon = 'sun' if self._theme() == 'light' else 'moon'
        self.theme_btn.setIcon(icon(theme_icon, c['text'], px(20)))
        self.more_btn.setIconSize(icon_sz)
        self.more_btn.setIcon(icon('more', c['text'], px(20)))

        action_sz = QSize(px(19), px(19))
        self.sync_btn.setIconSize(action_sz)
        self.sync_btn.setIcon(icon('refresh', c['text'], px(19)))
        self.create_btn.setIconSize(action_sz)
        self.create_btn.setIcon(icon('plus', '#ffffff', px(19)))
        self.cart_btn.setIconSize(action_sz)
        self.cart_btn.setIcon(icon('shopping-cart', c['text'], px(19)))
        if self._search_action is not None:
            self._search_action.setIcon(icon('search', c['text_dim'], px(18)))

    def _apply_responsive(self):
        """Переключает компактный (планшет) и широкий (ПК) режимы."""
        compact = self._is_compact()
        self._compact = compact

        self.brand_text.setVisible(not compact)
        self.est_label.setVisible(not compact)
        self.emp_label.setVisible(not compact)
        self.est_combo.setMinimumWidth(self._px(120))
        self.est_combo.setMaximumWidth(self._px(340))
        self.emp_combo.setMinimumWidth(self._px(110))
        self.emp_combo.setMaximumWidth(self._px(380))

        for btn, text in ((self.sync_btn, 'Синхронизация'),
                          (self.create_btn, 'Создать')):
            if compact:
                btn.setText('')
                btn.setProperty('compact', True)
                side = self._px(44)
                btn.setFixedSize(side, side)
            else:
                btn.setText(text)
                btn.setProperty('compact', False)
                btn.setMinimumSize(0, 0)
                btn.setMaximumSize(16777215, 16777215)
            self._repolish(btn)

        visible = self._categories_visible()
        self.toggle_cats_btn.blockSignals(True)
        self.toggle_cats_btn.setChecked(visible)
        self.toggle_cats_btn.blockSignals(False)

        self.left_panel.setFixedWidth(self._px(248))
        if compact:
            self.left_panel.setVisible(False)
            self.chips_scroll.setVisible(visible)
            self.chips_scroll.setFixedHeight(self._px(58))
        else:
            self.left_panel.setVisible(visible)
            self.chips_scroll.setVisible(False)

        margin = 12 if compact else 16
        self.body_layout.setContentsMargins(
            margin, 10 if compact else 14, margin, margin)
        self.body_layout.setSpacing(12 if compact else 14)

        self._update_cart_counter()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_resize_timer'):
            self._resize_timer.start()

    def _on_resize_debounce(self):
        if not hasattr(self, 'grid'):
            return
        new_compact = self._is_compact()
        cols, avail, compact, gap = self._layout_metrics()
        old_compact = self._compact
        if new_compact != old_compact:
            self._apply_responsive()
        if cols != self._last_cols or new_compact != old_compact:
            self._refresh_cards_after_style()

    def eventFilter(self, obj, event):
        if (hasattr(self, 'chips_scroll')
                and obj is self.chips_scroll.viewport()
                and event.type() == QEvent.Wheel):
            bar = self.chips_scroll.horizontalScrollBar()
            delta = event.angleDelta().y() or event.angleDelta().x()
            if delta:
                bar.setValue(bar.value() - delta)
                return True
        return super().eventFilter(obj, event)

    def _update_remote_label(self):
        c = self._colors()
        if not self.config.get('remote_print_enabled', True):
            self.remote_label.setText(
                f'<span style="color:{c["status_off"]}">●</span>&nbsp; Приём с сайта: выкл')
            return
        if self.offline or not self.api:
            self.remote_label.setText(
                f'<span style="color:{c["status_warn"]}">●</span>&nbsp; Приём с сайта: нет связи')
        else:
            self.remote_label.setText(
                f'<span style="color:{c["status_ok"]}">●</span>&nbsp; Приём с сайта: вкл')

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
            self.est_combo.setToolTip(self.est_combo.currentText())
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

    def _ensure_grid_layout(self, cols, gap):
        """QGridLayout не раскладывает больше 128 строк, поэтому для одной
        колонки используем QVBoxLayout."""
        kind = 'vbox' if cols == 1 else 'grid'
        if self._grid_kind != kind:
            old = self.grid_container.layout()
            if old is not None:
                QWidget().setLayout(old)
            if kind == 'vbox':
                layout = QVBoxLayout(self.grid_container)
            else:
                layout = QGridLayout(self.grid_container)
            layout.setContentsMargins(0, 0, 4, 4)
            layout.setAlignment(Qt.AlignTop)
            self.grid = layout
            self._grid_kind = kind
        self.grid.setSpacing(gap)
        if kind == 'grid':
            for i in range(max(cols, self.grid.columnCount())):
                self.grid.setColumnStretch(i, 0)
            for i in range(cols):
                self.grid.setColumnStretch(i, 1)

    def _show_blocked_placeholder(self):
        self._clear_grid()
        c = self._colors()
        self.results_label.setText('Заведение заблокировано')
        cols, avail, compact, gap = self._layout_metrics()
        self._last_cols = cols
        self._ensure_grid_layout(cols, gap)

        box = QWidget()
        box.setProperty('class', 'blocked-placeholder')
        lay = QVBoxLayout(box)
        lay.setContentsMargins(self._px(24), self._px(48),
                               self._px(24), self._px(48))
        lay.setSpacing(self._px(10))
        lay.setAlignment(Qt.AlignCenter)

        ic = QLabel()
        ic.setPixmap(pixmap('lock', c['text_muted'], self._px(48)))
        ic.setAlignment(Qt.AlignCenter)
        lay.addWidget(ic, 0, Qt.AlignHCenter)

        title = QLabel('Заведение заблокировано')
        title.setProperty('class', 'blocked-title')
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)

        text = QLabel(
            'Продлите подписку на сайте и нажмите «Синхронизация»\n'
            'или выберите другое заведение.'
        )
        text.setProperty('class', 'blocked-text')
        text.setAlignment(Qt.AlignCenter)
        text.setWordWrap(True)
        lay.addWidget(text)

        if self._grid_kind == 'vbox':
            self.grid.addWidget(box)
        else:
            self.grid.addWidget(box, 0, 0, 1, cols)

    def _on_establishment_changed(self, idx):
        self.est_combo.setToolTip(self.est_combo.currentText())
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

        self.emp_combo.setToolTip(self.emp_combo.currentText())
        self.emp_combo.blockSignals(False)

    def _on_employee_changed(self, idx):
        self.emp_combo.setToolTip(self.emp_combo.currentText())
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
        entries = [{
            'key': 'all',
            'name': 'Все маркировки',
            'count': len(self.labels),
            'color': None,
        }, {
            'key': 'uncategorized',
            'name': 'Без категории',
            'count': sum(1 for l in self.labels
                         if not l.get('category_id')),
            'color': None,
        }]
        for c in self.categories:
            entries.append({
                'key': c['id'],
                'name': c['name'],
                'count': sum(1 for l in self.labels
                             if l.get('category_id') == c['id']),
                'color': c.get('color'),
            })
        keys = [e['key'] for e in entries]
        if self.selected_category not in keys:
            self.selected_category = 'all'
        self._cat_entries = entries

        self.cat_list.setUpdatesEnabled(False)
        try:
            self.cat_list.clear()
            for e in entries:
                item = QListWidgetItem(e['name'])
                item.setData(Qt.UserRole, e['key'])
                item.setData(ROLE_COUNT, e['count'])
                item.setData(ROLE_COLOR, e['color'])
                item.setData(ROLE_NAME, e['name'])
                self.cat_list.addItem(item)
        finally:
            self.cat_list.setUpdatesEnabled(True)

        self._sync_category_selection()
        self._rebuild_chips()

    def _sync_category_selection(self):
        self.cat_list.blockSignals(True)
        try:
            self.cat_list.clearSelection()
            row = -1
            for i in range(self.cat_list.count()):
                item = self.cat_list.item(i)
                if item.data(Qt.UserRole) == self.selected_category:
                    row = i
                    break
            if row >= 0:
                self.cat_list.setCurrentRow(row)
        finally:
            self.cat_list.blockSignals(False)

        for key, btn in self._chip_buttons.items():
            btn.blockSignals(True)
            checked = key == self.selected_category
            if btn.isChecked() != checked:
                btn.setChecked(checked)
                btn.updateGeometry()
            btn.blockSignals(False)

    def _rebuild_chips(self):
        while self.chips_layout.count():
            child = self.chips_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        self._chip_buttons = {}
        for e in self._cat_entries:
            btn = QPushButton(f"{e['name']} ({e['count']})")
            btn.setProperty('class', 'chip')
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            btn.setCursor(Qt.PointingHandCursor)
            key = e['key']
            btn.clicked.connect(
                lambda checked=False, k=key: self._select_category(k))
            self.chips_layout.addWidget(btn)
            self._chip_buttons[key] = btn
        self.chips_layout.addStretch(1)
        self._sync_category_selection()

    def _select_category(self, key):
        if key == self.selected_category:
            self._sync_category_selection()
            return
        self.selected_category = key
        self._sync_category_selection()
        self.right_scroll.verticalScrollBar().setValue(0)
        self._render_labels()

    def _on_category_clicked(self, item):
        if item is None:
            return
        self._select_category(item.data(Qt.UserRole))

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

            cols, avail, compact, gap = self._layout_metrics()
            self._last_cols = cols
            self._compact = compact
            self._ensure_grid_layout(cols, gap)

            cat_name = next(
                (e['name'] for e in self._cat_entries
                 if e['key'] == self.selected_category), '')
            if self.search_text:
                self.results_label.setText(
                    f'Поиск: «{self.search_text}» · найдено {len(filtered)}')
            else:
                self.results_label.setText(
                    f'{cat_name or "Маркировки"} · {len(filtered)}')

            if not filtered:
                if self.search_text:
                    text = 'Ничего не найдено по запросу'
                elif self.selected_category != 'all':
                    text = 'В этой категории пока нет маркировок.'
                else:
                    text = ('Маркировок нет. Создайте их на сайте '
                            'и синхронизируйте.')
                empty = QLabel(text)
                empty.setProperty('class', 'empty')
                empty.setAlignment(Qt.AlignCenter)
                empty.setWordWrap(True)
                if self._grid_kind == 'vbox':
                    self.grid.addWidget(empty)
                else:
                    self.grid.addWidget(empty, 0, 0, 1, cols)
                return

            scale = settings.get_ui_scale(self.config)
            dark = self._theme() == 'dark'
            minimal = scale >= 1.5 - 1e-6
            cell = (avail - gap * (cols - 1)) / cols if cols > 0 else avail
            min_w = max(200, min(self._px(240), int(cell) - 2))
            for i, label in enumerate(filtered):
                card = LabelCard(label, scale=scale, dark=dark,
                                 min_width=min_w, minimal=minimal)
                card.print_requested.connect(self._print_label)
                card.add_to_cart_requested.connect(self._add_to_cart)
                if self._grid_kind == 'vbox':
                    self.grid.addWidget(card)
                else:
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
                self.status_label.setText(f'Синхронизация с ошибками: {errors[0]}')
            else:
                self.status_label.setText(
                    f'Синхронизация: {local_db.last_sync()}')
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
            self.status_label.setText(f'Синхронизация не удалась: {msg}')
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
            self.status_label.setText(f"Напечатано: {label['name']}")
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
        self.status_label.setText(f'Напечатано {count} этикеток')
        self._print_batch_worker = None

    def _on_print_batch_failed(self, msg):
        QMessageBox.warning(self, 'Ошибка печати', msg)
        self.status_label.setText(f'Ошибка печати: {msg}')
        self._print_batch_worker = None

    def _on_print_batch_cancelled(self):
        self.status_label.setText('Печать отменена')
        self._print_batch_worker = None

    # ---------- Поиск ----------

    def _on_search_changed(self, text):
        self.search_text = text.strip().lower()
        self._search_timer.start()

    def _apply_search(self):
        self.right_scroll.verticalScrollBar().setValue(0)
        self._render_labels()

    # ---------- Прочее ----------

    def _toggle_categories(self):
        visible = self.toggle_cats_btn.isChecked()
        self.config['categories_visible'] = visible
        settings.save_config(self.config)
        self._apply_responsive()
        self.right_scroll.verticalScrollBar().setValue(0)
        self._refresh_cards_after_style()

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
        theme = self._theme()
        scale = settings.get_ui_scale(self.config)
        self.setStyleSheet(build_qss(theme, scale))
        if not hasattr(self, 'cat_list'):
            return
        self._update_icons()
        self._cat_delegate.set_style(scale, self._colors())
        self.cat_list.doItemsLayout()
        self.cat_list.viewport().update()
        for btn in self._chip_buttons.values():
            self._repolish(btn)
        self._update_remote_label()
        self._update_cart_counter()

    def _toggle_theme(self):
        self.config['theme'] = (
            'dark' if self.config.get('theme', 'light') == 'light' else 'light'
        )
        settings.save_config(self.config)
        self._apply_theme()
        self._refresh_cards_after_style()

    def _refresh_cards_after_style(self):
        if not self.current_est:
            self._clear_grid()
            self.results_label.setText('')
            return
        if self._is_current_blocked():
            self._show_blocked_placeholder()
        else:
            self._render_labels()

    def _toggle_scale(self):
        current = self.config.get('ui_scale', 'normal')
        idx = self.SCALE_CYCLE.index(current) if current in self.SCALE_CYCLE else 0
        new = self.SCALE_CYCLE[(idx + 1) % len(self.SCALE_CYCLE)]
        self.config['ui_scale'] = new
        settings.save_config(self.config)
        self._apply_theme()
        self._apply_responsive()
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
        self.status_label.setText(f"Создано: {server_label['name']}")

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
        self.status_label.setText(f"Добавлено в корзину: {label['name']}")

    def _update_cart_counter(self):
        if not hasattr(self, 'cart_btn'):
            return
        count = (local_db.cart_count(self.current_est['id'])
                 if self.current_est else 0)
        self.cart_btn.setText(f'Корзина · {count}' if count > 0 else 'Корзина')
        self.cart_btn.setToolTip(f'Корзина ({count})' if count > 0 else 'Корзина')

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
                f'Корзина синхронизирована: {count} позиций')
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
            self._apply_responsive()
            self._refresh_cards_after_style()
            self._update_remote_label()
            self._update_warn_banner()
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
        c = self._colors()
        can_modify = self._can_modify()
        sz = self._px(18)

        def add(text, icon_name, slot, enabled=True):
            act = QAction(icon(icon_name, c['text'], sz), text, self)
            act.triggered.connect(slot)
            act.setEnabled(enabled)
            menu.addAction(act)
            return act

        add('Синхронизация', 'refresh', lambda: self._sync())
        add('Создать маркировку', 'plus', self._create_label, can_modify)
        add('Корзина', 'shopping-cart', self._open_cart, can_modify)

        menu.addSeparator()

        add('Сотрудники', 'users', self._open_employees, can_modify)
        add('Категории', 'tag', self._open_categories, can_modify)

        menu.addSeparator()

        add('Шаблон этикетки', 'layout', self._open_template_editor)
        add('Проверить обновления', 'download',
            lambda: self._check_updates(manual=True))

        menu.addSeparator()

        add('Настройки', 'settings', self._open_settings)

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
            self.status_label.setText('Шаблон этикетки сохранён')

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
                if getattr(dlg, 'update_ready', False):
                    log.info('Обновление скачано, перезапуск для установки')
                    self.status_label.setText(
                        'Перезапуск для установки обновления…')
                    QTimer.singleShot(200, self._quit_app)
                    return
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
                f'Подписка на «{self.current_est["name"]}» закончится '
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
            self.status_label.setText('Удалённая печать: принтер не выбран')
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
                f"Удалённая печать: {payload.get('name', '')}")

        except Exception as e:
            self._report_print_job(job_id, 'error', str(e))
            self.status_label.setText(f"Ошибка удалённой печати: {e}")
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
