# ui/settings_dialog.py
import copy

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QHBoxLayout,
    QLabel, QSpinBox, QComboBox, QPushButton, QCheckBox
)
from PyQt5.QtCore import Qt, QSize

import settings
from printer import list_printers, get_default_printer
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette
from label_sizes import LABEL_SIZES, DEFAULT_SIZE_KEY
from label_templates import clean_templates


class SettingsDialog(QDialog):
    def __init__(self, parent, config: dict):
        super().__init__(parent)
        self.config = config
        self.templates = copy.deepcopy(self.config.get('label_templates') or {})
        self._colors = current_palette()
        self._scale = settings.get_ui_scale(self.config)
        self.setWindowTitle('Настройки приложения')
        self.setStyleSheet(current_qss())
        self.setMinimumWidth(self._px(580))

        self._build_ui()

    def _px(self, value):
        return int(round(value * self._scale))

    def _build_ui(self):
        c = self._colors
        px = self._px
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(24), px(24), px(24), px(24))
        layout.setSpacing(px(14))

        header = QHBoxLayout()
        header.setSpacing(px(10))
        ic = QLabel()
        ic.setPixmap(pixmap('settings', c['accent_text'], px(24)))
        ic.setFixedSize(px(24), px(24))
        header.addWidget(ic)
        title = QLabel('Настройки')
        title.setProperty('class', 'title')
        header.addWidget(title, 1)
        layout.addLayout(header)

        form = QFormLayout()
        form.setSpacing(px(12))
        form.setHorizontalSpacing(px(14))
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        def add_row(text, field):
            lbl = QLabel(text)
            lbl.setProperty('class', 'field-label')
            form.addRow(lbl, field)

        # --- Принтер ---
        self.printer_combo = QComboBox()
        printers = list_printers()
        current = self.config.get('printer_name') or get_default_printer()
        if current and current not in printers:
            printers = [current] + printers
        if not printers:
            self.printer_combo.addItem('— принтеры не найдены —', userData=None)
        else:
            for p in printers:
                self.printer_combo.addItem(p, userData=p)
            if current in printers:
                self.printer_combo.setCurrentIndex(printers.index(current))
        add_row('Принтер по умолчанию:', self.printer_combo)

        # Физический размер этикетки
        self.size_combo = QComboBox()
        for key, cfg_size in LABEL_SIZES.items():
            self.size_combo.addItem(cfg_size["name"], userData=key)

        current_size = self.config.get('label_size', '58x60')
        idx = self.size_combo.findData(current_size)
        if idx >= 0:
            self.size_combo.setCurrentIndex(idx)

        self.size_combo.setToolTip(
            'Физический размер этикетки, которая заряжена в принтер.\n'
            'Должен совпадать с настройкой размера в драйвере принтера.'
        )
        add_row('Размер этикетки:', self.size_combo)

        self.template_btn = QPushButton(' Настроить внешний вид…')
        self.template_btn.setProperty('class', 'secondary')
        self.template_btn.setIcon(icon('layout', c['text'], px(18)))
        self.template_btn.setIconSize(QSize(px(18), px(18)))
        self.template_btn.setCursor(Qt.PointingHandCursor)
        self.template_btn.setToolTip(
            'Открыть визуальный редактор шаблона этикетки:\n'
            'расположение и текст полей, шрифты, линии'
        )
        self.template_btn.clicked.connect(self._edit_template)
        add_row('Шаблон этикетки:', self.template_btn)

        # --- Пауза между этикетками ---
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 5000)
        self.delay_spin.setSingleStep(50)
        self.delay_spin.setSuffix(' мс')
        self.delay_spin.setValue(int(self.config.get('print_delay_ms', 300)))
        self.delay_spin.setToolTip(
            'Пауза после каждой этикетки при печати корзины.\n'
            'Увеличьте, если принтер пропускает этикетки.'
        )
        add_row('Пауза между этикетками:', self.delay_spin)

        # --- Автосинхронизация ---
        self.auto_sync_on_start_check = QCheckBox('Синхронизировать при запуске')
        self.auto_sync_on_start_check.setChecked(
            bool(self.config.get('auto_sync_on_start', False))
        )
        add_row('Автосинхронизация при старте:', self.auto_sync_on_start_check)

        self.auto_sync_spin = QSpinBox()
        self.auto_sync_spin.setRange(0, 1440)
        self.auto_sync_spin.setSingleStep(5)
        self.auto_sync_spin.setSuffix(' мин')
        self.auto_sync_spin.setSpecialValueText('выкл.')
        self.auto_sync_spin.setValue(int(self.config.get('auto_sync_minutes', 0)))
        add_row('Автосинхронизация по таймеру:', self.auto_sync_spin)

        # --- Тема ---
        self.theme_combo = QComboBox()
        self.theme_combo.addItem('Светлая', userData='light')
        self.theme_combo.addItem('Тёмная', userData='dark')
        theme = self.config.get('theme', 'light')
        self.theme_combo.setCurrentIndex(0 if theme == 'light' else 1)
        add_row('Тема:', self.theme_combo)

        # --- Размер интерфейса ---
        self.scale_combo = QComboBox()
        self.scale_combo.addItem('Обычный', userData='normal')
        self.scale_combo.addItem('Крупный (для слабовидящих)', userData='large')
        self.scale_combo.addItem('Очень крупный', userData='xlarge')
        scale = self.config.get('ui_scale', 'normal')
        idx = {'normal': 0, 'large': 1, 'xlarge': 2}.get(scale, 0)
        self.scale_combo.setCurrentIndex(idx)
        add_row('Размер интерфейса:', self.scale_combo)

        # --- Удалённая печать с сайта ---
        self.remote_print_check = QCheckBox('Разрешить печать с сайта')
        self.remote_print_check.setChecked(
            bool(self.config.get('remote_print_enabled', True))
        )
        self.remote_print_check.setToolTip(
            'Если включено, планшет будет принимать задания на печать\n'
            'со страницы «Печать» на сайте (с телефона официанта и т.д.).'
        )
        add_row('Печать с сайта:', self.remote_print_check)

        # --- Проверка обновлений ---
        self.update_check = QCheckBox('Проверять обновления при запуске')
        self.update_check.setChecked(
            bool(self.config.get('check_updates_on_start', True))
        )
        self.update_check.setToolTip(
            'Раз в сутки проверять новые версии на GitHub.\n'
            'Проверить вручную можно в меню «Ещё» → «Проверить обновления».'
        )
        add_row('Обновления:', self.update_check)

        layout.addLayout(form)

        hint = QLabel(
            'Подсказка по паузе: если при печати корзины принтер иногда '
            'пропускает этикетки — увеличьте до 400–600 мс.'
        )
        hint.setProperty('class', 'hint')
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # --- Кнопки ---
        btns = QHBoxLayout()
        btns.setSpacing(px(8))
        btns.addStretch()

        cancel_btn = QPushButton('Отмена')
        cancel_btn.setProperty('class', 'secondary')
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setMinimumHeight(px(44))
        cancel_btn.setMinimumWidth(px(110))
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)

        save_btn = QPushButton(' Сохранить')
        save_btn.setProperty('class', 'success')
        save_btn.setIcon(icon('check', '#ffffff', px(18)))
        save_btn.setIconSize(QSize(px(18), px(18)))
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setMinimumHeight(px(44))
        save_btn.setMinimumWidth(px(140))
        save_btn.clicked.connect(self._save)
        btns.addWidget(save_btn)

        layout.addLayout(btns)

    def _edit_template(self):
        from ui.label_template_dialog import LabelTemplateDialog
        size_key = self.size_combo.currentData() or DEFAULT_SIZE_KEY
        dlg = LabelTemplateDialog(self, size_key, self.templates)
        if dlg.exec_() == LabelTemplateDialog.Accepted:
            self.templates = dlg.get_templates()

    def _save(self):
        printer = self.printer_combo.currentData()
        if printer:
            self.config['printer_name'] = printer

        self.config['print_delay_ms'] = int(self.delay_spin.value())
        self.config['auto_sync_minutes'] = int(self.auto_sync_spin.value())
        self.config['auto_sync_on_start'] = bool(
            self.auto_sync_on_start_check.isChecked()
        )
        self.config['theme'] = self.theme_combo.currentData()
        self.config['ui_scale'] = self.scale_combo.currentData()
        self.config['remote_print_enabled'] = bool(
            self.remote_print_check.isChecked()
        )
        self.config['check_updates_on_start'] = bool(
            self.update_check.isChecked()
        )
        self.config['label_templates'] = clean_templates(self.templates)

        size_key = self.size_combo.currentData()
        settings.apply_label_size(self.config, size_key)

        settings.save_config(self.config)
        self.accept()
