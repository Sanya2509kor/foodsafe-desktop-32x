# ui/create_label_dialog.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QComboBox, QSpinBox, QPushButton,
    QMessageBox, QCheckBox, QDateTimeEdit,
)
from PyQt5.QtCore import Qt, QDateTime, QSize

import settings
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette


class CreateLabelDialog(QDialog):
    """
    Диалог создания маркировки.
    Возвращает dict с данными при accept().
    """

    def __init__(self, parent, establishment, categories, employees,
                 current_employee_id=None):
        super().__init__(parent)
        self.establishment = establishment
        self.categories = categories        # список dict
        self.employees = employees          # список dict
        self.current_employee_id = current_employee_id
        self._colors = current_palette()
        self._scale = settings.get_ui_scale(settings.load_config())

        self.setWindowTitle(f'Новая маркировка — {establishment["name"]}')
        self.setStyleSheet(current_qss())
        self.setMinimumWidth(self._px(520))

        self._build_ui()

    def _px(self, value):
        return int(round(value * self._scale))

    def _build_ui(self):
        c = self._colors
        px = self._px
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(24), px(24), px(24), px(24))
        layout.setSpacing(px(12))

        header = QHBoxLayout()
        header.setSpacing(px(10))
        ic = QLabel()
        ic.setPixmap(pixmap('plus', c['accent_text'], px(24)))
        ic.setFixedSize(px(24), px(24))
        header.addWidget(ic)
        title = QLabel('Новая маркировка')
        title.setProperty('class', 'title')
        header.addWidget(title, 1)
        layout.addLayout(header)

        subtitle = QLabel(f'Заведение: {self.establishment["name"]}')
        subtitle.setProperty('class', 'subtitle')
        layout.addWidget(subtitle)

        layout.addSpacing(px(6))

        form = QFormLayout()
        form.setSpacing(px(12))
        form.setHorizontalSpacing(px(14))
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        def add_row(text, field):
            lbl = QLabel(text)
            lbl.setProperty('class', 'field-label')
            form.addRow(lbl, field)

        # --- Название ---
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText('Например: Салат Цезарь')
        self.name_input.setMaxLength(200)
        self.name_input.setMinimumHeight(px(42))
        add_row('Название *', self.name_input)

        # --- Категория ---
        self.category_combo = QComboBox()
        self.category_combo.addItem('Без категории', userData=None)
        for cat in self.categories:
            self.category_combo.addItem(cat['name'], userData=cat['id'])
        self.category_combo.setMinimumHeight(px(42))
        add_row('Категория', self.category_combo)

        # --- Температура ---
        self.temp_input = QLineEdit('+4°C до +6°C')
        self.temp_input.setMaxLength(50)
        self.temp_input.setMinimumHeight(px(42))
        add_row('Темп. хранения', self.temp_input)

        # --- Срок хранения ---
        row = QHBoxLayout()
        row.setSpacing(px(8))
        self.duration_input = QSpinBox()
        self.duration_input.setRange(1, 10000)
        self.duration_input.setValue(24)
        self.duration_input.setMinimumWidth(px(110))
        self.duration_input.setMinimumHeight(px(42))
        row.addWidget(self.duration_input)

        self.unit_combo = QComboBox()
        self.unit_combo.addItem('часов', userData='hours')
        self.unit_combo.addItem('суток', userData='days')
        self.unit_combo.setMinimumWidth(px(120))
        self.unit_combo.setMinimumHeight(px(42))
        row.addWidget(self.unit_combo)
        row.addStretch()
        add_row('Срок хранения *', row)

        # --- Сотрудник (кто маркирует) ---
        self.employee_combo = QComboBox()
        self.employee_combo.addItem('— не выбран —', userData=None)
        for e in self.employees:
            label = e['name']
            if e.get('position'):
                label += f" ({e['position']})"
            self.employee_combo.addItem(label, userData=e['id'])
        self.employee_combo.setMinimumHeight(px(42))

        # Предустановить текущего сотрудника
        if self.current_employee_id:
            for i in range(self.employee_combo.count()):
                if self.employee_combo.itemData(i) == self.current_employee_id:
                    self.employee_combo.setCurrentIndex(i)
                    break
        add_row('Создал', self.employee_combo)

        layout.addLayout(form)

        layout.addSpacing(px(8))

        # Кнопки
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

        self.create_btn = QPushButton(' Создать')
        self.create_btn.setProperty('class', 'success')
        self.create_btn.setIcon(icon('check', '#ffffff', px(18)))
        self.create_btn.setIconSize(QSize(px(18), px(18)))
        self.create_btn.setCursor(Qt.PointingHandCursor)
        self.create_btn.setMinimumHeight(px(44))
        self.create_btn.setMinimumWidth(px(140))
        self.create_btn.clicked.connect(self._on_create)
        btns.addWidget(self.create_btn)

        layout.addLayout(btns)

        self.name_input.setFocus()
        self.name_input.returnPressed.connect(self._on_create)

    def _on_create(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, 'Заполните поле',
                                'Название не может быть пустым')
            self.name_input.setFocus()
            return

        duration = self.duration_input.value()
        if duration <= 0:
            QMessageBox.warning(self, 'Ошибка',
                                'Срок хранения должен быть больше 0')
            return

        self.result_data = {
            'name': name,
            'category_id': self.category_combo.currentData(),
            'storage_temperature': self.temp_input.text().strip() or '+4°C до +6°C',
            'storage_duration': duration,
            'duration_unit': self.unit_combo.currentData(),
            'employee_id': self.employee_combo.currentData(),
        }
        self.accept()