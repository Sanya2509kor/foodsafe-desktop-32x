# ui/label_template_dialog.py
"""Визуальный редактор шаблона этикетки."""
import copy

from PyQt5.QtCore import Qt, QRectF, QSize, pyqtSignal
from PyQt5.QtGui import QPainter, QPen, QColor
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QListWidget, QListWidgetItem, QCheckBox, QLineEdit, QDoubleSpinBox,
    QFormLayout, QWidget, QSplitter, QScrollArea, QMessageBox, QSizePolicy,
)

from label_sizes import LABEL_SIZES, DEFAULT_SIZE_KEY, get_size
from label_templates import (
    default_template, normalize_template, normalize_element,
    clean_templates, element_title, sample_data, PLACEHOLDERS,
)
from label_renderer import render_label_pixmap, MM_TO_PX
import settings
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette


class LabelPreview(QWidget):
    """Предпросмотр этикетки с перетаскиванием элементов мышью."""

    elementSelected = pyqtSignal(int)
    elementMoved = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 420)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._template = {'elements': []}
        self._size_key = None
        self._width_mm = 58.0
        self._height_mm = 60.0
        self._pm = None
        self._data = sample_data()
        self._selected = -1
        self._drag_index = None
        self._drag_start = None
        self._orig_xy = None
        self.setToolTip('Перетаскивайте элементы мышью, чтобы менять их положение')

    def set_template(self, template, size_key):
        self._template = template
        self._size_key = size_key
        cfg = get_size(size_key)
        self._width_mm = float(cfg['width_mm'])
        self._height_mm = float(cfg['height_mm'])
        self._rerender()

    def set_selected(self, index):
        self._selected = index
        self.update()

    def _rerender(self):
        if not self._size_key:
            return
        self._pm = render_label_pixmap(
            self._data, self._size_key, template=self._template)
        self.update()

    def _scale_info(self):
        if self._pm is None or self._pm.width() <= 0:
            return 0.0, 0.0, 1.0
        margin = 14.0
        avail_w = max(10.0, self.width() - 2 * margin)
        avail_h = max(10.0, self.height() - 2 * margin)
        zoom = min(avail_w / self._pm.width(), avail_h / self._pm.height())
        zoom = max(0.2, min(4.0, zoom))
        ox = (self.width() - self._pm.width() * zoom) / 2.0
        oy = (self.height() - self._pm.height() * zoom) / 2.0
        return ox, oy, zoom

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            if self._pm is None:
                return
            ox, oy, zoom = self._scale_info()
            target = QRectF(
                ox, oy,
                self._pm.width() * zoom, self._pm.height() * zoom,
            )
            painter.drawPixmap(target, self._pm, QRectF(self._pm.rect()))
            painter.setPen(QPen(QColor('#adb5bd'), 1))
            painter.drawRect(target)

            elements = self._template.get('elements', [])
            if 0 <= self._selected < len(elements):
                el = elements[self._selected]
                x = ox + el['x'] * MM_TO_PX * zoom
                y = oy + el['y'] * MM_TO_PX * zoom
                w = el['w'] * MM_TO_PX * zoom
                if el.get('kind') == 'line':
                    h = max(6.0, 4.0 * zoom)
                    rect = QRectF(x, y - h / 2.0, w, h)
                else:
                    h = el.get('h', 5.0) * MM_TO_PX * zoom
                    rect = QRectF(x, y, w, h)
                painter.setPen(QPen(QColor('#0d6efd'), 2, Qt.DashLine))
                painter.setBrush(Qt.NoBrush)
                painter.drawRect(rect)
        finally:
            painter.end()

    def _pos_to_mm(self, pos):
        ox, oy, zoom = self._scale_info()
        if zoom <= 0:
            return -1.0, -1.0
        return (
            (pos.x() - ox) / (zoom * MM_TO_PX),
            (pos.y() - oy) / (zoom * MM_TO_PX),
        )

    def _hit_test(self, mx, my):
        elements = self._template.get('elements', [])
        for i in range(len(elements) - 1, -1, -1):
            el = elements[i]
            if not el.get('enabled', True):
                continue
            if el.get('kind') == 'line':
                if (abs(my - el['y']) <= 1.5
                        and el['x'] - 0.5 <= mx <= el['x'] + el['w'] + 0.5):
                    return i
            else:
                if (el['x'] <= mx <= el['x'] + el['w']
                        and el['y'] <= my <= el['y'] + el['h']):
                    return i
        return -1

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        mx, my = self._pos_to_mm(event.pos())
        idx = self._hit_test(mx, my)
        self._selected = idx
        self.elementSelected.emit(idx)
        if idx >= 0:
            el = self._template['elements'][idx]
            self._drag_index = idx
            self._drag_start = (mx, my)
            self._orig_xy = (el['x'], el['y'])
        else:
            self._drag_index = None
        self.update()

    def mouseMoveEvent(self, event):
        if self._drag_index is None or not (event.buttons() & Qt.LeftButton):
            return
        mx, my = self._pos_to_mm(event.pos())
        dx = mx - self._drag_start[0]
        dy = my - self._drag_start[1]
        elements = self._template.get('elements', [])
        if not (0 <= self._drag_index < len(elements)):
            return
        el = elements[self._drag_index]
        new_x = self._orig_xy[0] + dx
        new_y = self._orig_xy[1] + dy

        max_x = max(0.0, self._width_mm - el['w'])
        new_x = max(0.0, min(max_x, new_x))
        if el.get('kind') == 'line':
            new_y = max(0.0, min(self._height_mm, new_y))
        else:
            max_y = max(0.0, self._height_mm - el['h'])
            new_y = max(0.0, min(max_y, new_y))

        new_x = round(new_x, 1)
        new_y = round(new_y, 1)
        if el['x'] != new_x or el['y'] != new_y:
            el['x'] = new_x
            el['y'] = new_y
            self.elementMoved.emit(self._drag_index)
            self._rerender()

    def mouseReleaseEvent(self, event):
        self._drag_index = None
        self._drag_start = None
        self._orig_xy = None
        super().mouseReleaseEvent(event)


class LabelTemplateDialog(QDialog):
    def __init__(self, parent, size_key, templates=None):
        super().__init__(parent)
        self._colors = current_palette()
        self._scale = settings.get_ui_scale(settings.load_config())
        self.setWindowTitle('Шаблон этикетки')
        self.setStyleSheet(current_qss())
        self.resize(self._px(1160), self._px(800))

        self._work = copy.deepcopy(templates) if isinstance(templates, dict) else {}
        self._result_templates = clean_templates(copy.deepcopy(self._work))
        if size_key not in LABEL_SIZES:
            size_key = DEFAULT_SIZE_KEY
        self._size_key = size_key
        raw = self._work.get(size_key)
        self._template = (normalize_template(raw, size_key)
                          if raw is not None else default_template(size_key))
        self._selected = -1
        self._updating = False

        self._build_ui()
        self._connect_signals()
        self._apply_size_limits()
        self._rebuild_list()
        self._select_element(
            0 if self._template.get('elements') else -1, update_preview=True)

    # ---------- UI ----------

    def _px(self, value):
        return int(round(value * self._scale))

    def _build_ui(self):
        c = self._colors
        px = self._px
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(20), px(20), px(20), px(20))
        layout.setSpacing(px(12))

        header = QHBoxLayout()
        header.setSpacing(px(8))
        ic = QLabel()
        ic.setPixmap(pixmap('layout', c['accent_text'], px(24)))
        ic.setFixedSize(px(24), px(24))
        header.addWidget(ic)
        title = QLabel('Шаблон этикетки')
        title.setProperty('class', 'title')
        header.addWidget(title)
        header.addStretch()

        size_lbl = QLabel('Размер:')
        size_lbl.setProperty('class', 'field-label')
        header.addWidget(size_lbl)
        self.size_combo = QComboBox()
        for key, cfg_size in LABEL_SIZES.items():
            self.size_combo.addItem(cfg_size['name'], userData=key)
        idx = self.size_combo.findData(self._size_key)
        if idx >= 0:
            self.size_combo.setCurrentIndex(idx)
        self.size_combo.setMinimumWidth(px(160))
        header.addWidget(self.size_combo)

        self.reset_btn = QPushButton(' По умолчанию')
        self.reset_btn.setProperty('class', 'secondary')
        self.reset_btn.setIcon(icon('refresh', c['text'], px(17)))
        self.reset_btn.setIconSize(QSize(px(17), px(17)))
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        header.addWidget(self.reset_btn)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        # --- Левая часть: предпросмотр ---
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)
        self.preview = LabelPreview(self)
        left_layout.addWidget(self.preview, 1)
        hint = QLabel(
            'Перетаскивайте элементы мышью прямо на макете. '
            'Клик по элементу выделяет его для настройки справа. '
            'Показан пример с тестовыми данными.'
        )
        hint.setProperty('class', 'hint')
        hint.setWordWrap(True)
        left_layout.addWidget(hint)
        splitter.addWidget(left)

        # --- Правая часть: список и свойства ---
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 0, 0, 0)
        right_layout.setSpacing(8)

        list_title = QLabel('Элементы на этикетке')
        list_title.setProperty('class', 'field-label')
        right_layout.addWidget(list_title)

        self.list = QListWidget()
        self.list.setMinimumHeight(150)
        self.list.setMaximumHeight(220)
        right_layout.addWidget(self.list)

        list_btns = QHBoxLayout()
        list_btns.setSpacing(px(6))
        btn_icon_sz = QSize(px(17), px(17))
        self.add_text_btn = QPushButton(' Текст')
        self.add_text_btn.setProperty('class', 'secondary')
        self.add_text_btn.setIcon(icon('plus', c['text'], px(17)))
        self.add_text_btn.setIconSize(btn_icon_sz)
        self.add_text_btn.setCursor(Qt.PointingHandCursor)
        list_btns.addWidget(self.add_text_btn)
        self.add_line_btn = QPushButton(' Линия')
        self.add_line_btn.setProperty('class', 'secondary')
        self.add_line_btn.setIcon(icon('plus', c['text'], px(17)))
        self.add_line_btn.setIconSize(btn_icon_sz)
        self.add_line_btn.setCursor(Qt.PointingHandCursor)
        list_btns.addWidget(self.add_line_btn)
        self.del_btn = QPushButton(' Удалить')
        self.del_btn.setProperty('class', 'danger')
        self.del_btn.setIcon(icon('trash', '#ffffff', px(17)))
        self.del_btn.setIconSize(btn_icon_sz)
        self.del_btn.setCursor(Qt.PointingHandCursor)
        list_btns.addWidget(self.del_btn)
        list_btns.addStretch()
        right_layout.addLayout(list_btns)

        self.no_sel_label = QLabel('Выберите элемент в списке или на макете')
        self.no_sel_label.setProperty('class', 'hint')
        self.no_sel_label.setAlignment(Qt.AlignCenter)
        self.no_sel_label.setWordWrap(True)
        right_layout.addWidget(self.no_sel_label)

        self.props_scroll = QScrollArea()
        self.props_scroll.setWidgetResizable(True)
        self.props_scroll.setFrameShape(QScrollArea.NoFrame)
        self.props_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.props_container = QWidget()
        self.props_container.setSizePolicy(QSizePolicy.Expanding,
                                          QSizePolicy.Preferred)
        props_layout = QVBoxLayout(self.props_container)
        props_layout.setContentsMargins(0, 0, 4, 0)
        props_layout.setSpacing(8)

        self.form = QFormLayout()
        self.form.setSpacing(8)
        self._rows = {}

        self.enabled_check = QCheckBox('Показывать на этикетке')
        self._add_row('enabled', '', self.enabled_check)

        self.x_spin = self._make_mm_spin(58.0, 1, 0.5)
        self._add_row('x', 'X (отступ слева):', self.x_spin)
        self.y_spin = self._make_mm_spin(60.0, 1, 0.5)
        self._add_row('y', 'Y (отступ сверху):', self.y_spin)
        self.w_spin = self._make_mm_spin(58.0, 1, 0.5)
        self._add_row('w', 'Ширина:', self.w_spin)
        self.h_spin = self._make_mm_spin(60.0, 1, 0.5)
        self._add_row('h', 'Высота:', self.h_spin)

        # Текстовые свойства (в одном контейнере: поле + подсказка + вставка)
        text_container = QWidget()
        tv = QVBoxLayout(text_container)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(4)

        self.text_edit = QLineEdit()
        self.text_edit.setPlaceholderText('Например: {name} или Годен до:')
        tv.addWidget(self.text_edit)

        self.insert_combo = QComboBox()
        self.insert_combo.addItem('Вставить поле…', userData=None)
        for placeholder, title in PLACEHOLDERS:
            self.insert_combo.addItem(f'{title}  {placeholder}',
                                      userData=placeholder)
        self.insert_combo.setToolTip(
            'Вставьте подстановку в текст на месте курсора')
        tv.addWidget(self.insert_combo)

        self.text_hint = QLabel(
            'Подстановки: {name}, {print_time_str}, {expiration_time_str}, '
            '{storage_temperature}, {storage_period_text}, {marked_by}. '
            'Фигурные скобки в тексте лучше не использовать для другого.'
        )
        self.text_hint.setProperty('class', 'hint')
        self.text_hint.setWordWrap(True)
        tv.addWidget(self.text_hint)
        self._add_row('text', 'Текст:', text_container)

        self.font_spin = self._make_mm_spin(30.0, 2, 0.1)
        self.font_spin.setRange(0.5, 30.0)
        self._add_row('font', 'Размер шрифта:', self.font_spin)

        self.fit_check = QCheckBox('Уменьшать шрифт, если текст не помещается')
        self._add_row('fit', '', self.fit_check)

        self.min_font_spin = self._make_mm_spin(30.0, 2, 0.1)
        self.min_font_spin.setRange(0.5, 30.0)
        self._add_row('min_font', 'Минимальный шрифт:', self.min_font_spin)

        self.bold_check = QCheckBox('Жирный шрифт')
        self._add_row('bold', '', self.bold_check)

        self.align_combo = QComboBox()
        self.align_combo.addItem('По левому краю', userData='left')
        self.align_combo.addItem('По центру', userData='center')
        self.align_combo.addItem('По правому краю', userData='right')
        self._add_row('align', 'Выравнивание:', self.align_combo)

        self.uppercase_check = QCheckBox('Печатать ЗАГЛАВНЫМИ буквами')
        self._add_row('uppercase', '', self.uppercase_check)

        self.hide_empty_check = QCheckBox(
            'Скрыть элемент, если подставленное значение пустое')
        self._add_row('hide_empty', '', self.hide_empty_check)

        props_layout.addLayout(self.form)
        props_layout.addStretch()
        self.props_scroll.setWidget(self.props_container)
        right_layout.addWidget(self.props_scroll, 1)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([self._px(600), self._px(520)])

        # --- Кнопки внизу ---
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
        save_btn.clicked.connect(self._on_accept)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _add_row(self, key, label_text, widget):
        if not label_text:
            self.form.addRow(widget)
            self._rows[key] = (None, widget)
            return
        label = QLabel(label_text)
        label.setProperty('class', 'field-label')
        self.form.addRow(label, widget)
        self._rows[key] = (label, widget)

    @staticmethod
    def _make_mm_spin(max_value, decimals=1, step=0.5):
        sp = QDoubleSpinBox()
        sp.setRange(0.0, max_value)
        sp.setDecimals(decimals)
        sp.setSingleStep(step)
        sp.setSuffix(' мм')
        sp.setKeyboardTracking(False)
        return sp

    def _connect_signals(self):
        self.size_combo.currentIndexChanged.connect(self._on_size_changed)
        self.reset_btn.clicked.connect(self._reset_default)
        self.list.currentRowChanged.connect(self._on_list_row_changed)
        self.add_text_btn.clicked.connect(self._add_text)
        self.add_line_btn.clicked.connect(self._add_line)
        self.del_btn.clicked.connect(self._delete_selected)
        self.preview.elementSelected.connect(self._on_preview_selected)
        self.preview.elementMoved.connect(self._on_preview_moved)

        self.enabled_check.toggled.connect(self._on_prop_changed)
        self.text_edit.textEdited.connect(self._on_prop_changed)
        self.insert_combo.activated.connect(self._insert_placeholder)
        self.x_spin.valueChanged.connect(self._on_prop_changed)
        self.y_spin.valueChanged.connect(self._on_prop_changed)
        self.w_spin.valueChanged.connect(self._on_prop_changed)
        self.h_spin.valueChanged.connect(self._on_prop_changed)
        self.font_spin.valueChanged.connect(self._on_prop_changed)
        self.min_font_spin.valueChanged.connect(self._on_prop_changed)
        self.fit_check.toggled.connect(self._on_prop_changed)
        self.bold_check.toggled.connect(self._on_prop_changed)
        self.align_combo.currentIndexChanged.connect(self._on_prop_changed)
        self.uppercase_check.toggled.connect(self._on_prop_changed)
        self.hide_empty_check.toggled.connect(self._on_prop_changed)

    def _apply_size_limits(self):
        cfg = get_size(self._size_key)
        W = float(cfg['width_mm'])
        H = float(cfg['height_mm'])
        for spin, max_value in (
            (self.x_spin, W), (self.y_spin, H),
            (self.w_spin, W), (self.h_spin, H),
        ):
            self._updating = True
            spin.setRange(0.5 if spin in (self.w_spin, self.h_spin) else 0.0,
                          max_value)
            self._updating = False

    def _update_preview(self):
        self.preview.set_template(self._template, self._size_key)
        self.preview.set_selected(self._selected)

    def _rebuild_list(self):
        self.list.blockSignals(True)
        self.list.clear()
        for i, el in enumerate(self._template.get('elements', [])):
            title = element_title(el)
            if not el.get('enabled', True):
                title += ' (скрыт)'
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, i)
            self.list.addItem(item)
        if 0 <= self._selected < self.list.count():
            self.list.setCurrentRow(self._selected)
        else:
            self.list.clearSelection()
        self.list.blockSignals(False)

    def _select_element(self, index, update_preview=False):
        elements = self._template.get('elements', [])
        if index is not None and 0 <= index < len(elements):
            self._selected = index
        else:
            self._selected = -1
        self.preview.set_selected(self._selected)

        self.list.blockSignals(True)
        if self._selected >= 0:
            self.list.setCurrentRow(self._selected)
        else:
            self.list.clearSelection()
            self.list.setCurrentRow(-1)
        self.list.blockSignals(False)

        has = 0 <= self._selected < len(elements)
        self.props_container.setVisible(has)
        self.no_sel_label.setVisible(not has)
        self.del_btn.setEnabled(has)
        if update_preview:
            self._update_preview()
        if not has:
            return

        el = elements[self._selected]
        is_line = el.get('kind') == 'line'
        text_row_keys = (
            'text', 'h', 'font', 'min_font', 'fit', 'bold',
            'align', 'uppercase', 'hide_empty',
        )
        for key in text_row_keys:
            label, widget = self._rows[key]
            if label is not None:
                label.setVisible(not is_line)
            widget.setVisible(not is_line)

        self._updating = True
        try:
            self.enabled_check.setChecked(bool(el.get('enabled', True)))
            self.x_spin.setValue(float(el.get('x', 0.0)))
            self.y_spin.setValue(float(el.get('y', 0.0)))
            self.w_spin.setValue(float(el.get('w', 5.0)))
            if is_line:
                self.h_spin.setValue(0.0)
            else:
                self.text_edit.setText(el.get('text', ''))
                self.h_spin.setValue(float(el.get('h', 5.0)))
                self.font_spin.setValue(float(el.get('font_mm', 3.0)))
                self.min_font_spin.setValue(float(el.get('min_font_mm', 1.5)))
                self.fit_check.setChecked(bool(el.get('fit', True)))
                self.min_font_spin.setEnabled(bool(el.get('fit', True)))
                self.bold_check.setChecked(bool(el.get('bold', True)))
                align_idx = self.align_combo.findData(el.get('align', 'center'))
                self.align_combo.setCurrentIndex(max(0, align_idx))
                self.uppercase_check.setChecked(bool(el.get('uppercase', False)))
                self.hide_empty_check.setChecked(
                    bool(el.get('hide_if_empty', False)))
        finally:
            self._updating = False

    # ---------- Обработчики ----------

    def _on_list_row_changed(self, row):
        if row < 0:
            return
        self._select_element(row)

    def _on_preview_selected(self, index):
        self._select_element(index)

    def _on_preview_moved(self, index):
        elements = self._template.get('elements', [])
        if not (0 <= index < len(elements)):
            return
        el = elements[index]
        self._updating = True
        try:
            self.x_spin.setValue(float(el.get('x', 0.0)))
            self.y_spin.setValue(float(el.get('y', 0.0)))
        finally:
            self._updating = False

    def _insert_placeholder(self, combo_index):
        placeholder = self.insert_combo.itemData(combo_index)
        if not placeholder:
            return
        cursor = self.text_edit.cursorPosition()
        text = self.text_edit.text()
        self.text_edit.setText(text[:cursor] + placeholder + text[cursor:])
        self.text_edit.setCursorPosition(cursor + len(placeholder))
        self._updating = True
        self.insert_combo.setCurrentIndex(0)
        self._updating = False
        self._on_prop_changed()

    def _on_prop_changed(self, *args):
        if self._updating:
            return
        elements = self._template.get('elements', [])
        if not (0 <= self._selected < len(elements)):
            return
        el = elements[self._selected]
        sender = self.sender()

        if el.get('kind') == 'line':
            el['enabled'] = bool(self.enabled_check.isChecked())
            el['x'] = round(float(self.x_spin.value()), 1)
            el['y'] = round(float(self.y_spin.value()), 1)
            el['w'] = round(float(self.w_spin.value()), 1)
            self._after_element_changed()
            return

        el['enabled'] = bool(self.enabled_check.isChecked())
        el['text'] = self.text_edit.text()
        el['x'] = round(float(self.x_spin.value()), 1)
        el['y'] = round(float(self.y_spin.value()), 1)
        el['w'] = round(float(self.w_spin.value()), 1)
        el['h'] = round(float(self.h_spin.value()), 1)
        font = float(self.font_spin.value())
        min_font = float(self.min_font_spin.value())
        if min_font > font:
            min_font = font
            self._updating = True
            self.min_font_spin.setValue(font)
            self._updating = False
        el['font_mm'] = round(font, 2)
        el['min_font_mm'] = round(min_font, 2)
        fit = bool(self.fit_check.isChecked())
        el['fit'] = fit
        self.min_font_spin.setEnabled(fit)
        el['bold'] = bool(self.bold_check.isChecked())
        el['align'] = self.align_combo.currentData() or 'center'
        el['uppercase'] = bool(self.uppercase_check.isChecked())
        el['hide_if_empty'] = bool(self.hide_empty_check.isChecked())
        self._after_element_changed()

    def _after_element_changed(self):
        idx = self._selected
        elements = self._template.get('elements', [])
        item = self.list.item(idx) if 0 <= idx < self.list.count() else None
        if item is not None and 0 <= idx < len(elements):
            title = element_title(elements[idx])
            if not elements[idx].get('enabled', True):
                title += ' (скрыт)'
            item.setText(title)
        self._update_preview()

    def _unique_custom_id(self, prefix):
        ids = {el.get('id') for el in self._template.get('elements', [])}
        n = 1
        while f'{prefix}{n}' in ids:
            n += 1
        return f'{prefix}{n}'

    def _add_text(self):
        cfg = get_size(self._size_key)
        W = float(cfg['width_mm'])
        H = float(cfg['height_mm'])
        new_el = normalize_element({
            'id': self._unique_custom_id('text'),
            'kind': 'text',
            'enabled': True,
            'text': 'Новый текст',
            'x': 4.0,
            'y': max(0.5, H - 9.0),
            'w': W - 8.0,
            'h': 5.0,
            'font_mm': 3.0,
            'min_font_mm': 1.5,
            'fit': True,
            'bold': False,
            'align': 'center',
            'uppercase': False,
            'hide_if_empty': False,
        }, self._size_key)
        self._template.setdefault('elements', []).append(new_el)
        self._selected = len(self._template['elements']) - 1
        self._rebuild_list()
        self._select_element(self._selected, update_preview=True)

    def _add_line(self):
        cfg = get_size(self._size_key)
        W = float(cfg['width_mm'])
        H = float(cfg['height_mm'])
        new_el = normalize_element({
            'id': self._unique_custom_id('line'),
            'kind': 'line',
            'enabled': True,
            'x': 2.0,
            'y': round(H / 2.0, 1),
            'w': W - 4.0,
        }, self._size_key)
        self._template.setdefault('elements', []).append(new_el)
        self._selected = len(self._template['elements']) - 1
        self._rebuild_list()
        self._select_element(self._selected, update_preview=True)

    def _delete_selected(self):
        elements = self._template.get('elements', [])
        if not (0 <= self._selected < len(elements)):
            return
        title = element_title(elements[self._selected])
        reply = QMessageBox.question(
            self, 'Удалить элемент?',
            f'Удалить «{title}» из шаблона?',
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        idx = self._selected
        del elements[idx]
        self._selected = min(idx, len(elements) - 1)
        self._rebuild_list()
        self._select_element(self._selected, update_preview=True)

    def _reset_default(self):
        name = get_size(self._size_key)['name']
        reply = QMessageBox.question(
            self, 'Сбросить шаблон?',
            f'Вернуть стандартный вид этикетки {name}?\n'
            f'Все изменения этого размера будут потеряны.',
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self._template = default_template(self._size_key)
        self._selected = 0 if self._template.get('elements') else -1
        self._rebuild_list()
        self._select_element(self._selected, update_preview=True)

    def _on_size_changed(self, combo_index):
        old_key = self._size_key
        if old_key:
            self._work[old_key] = copy.deepcopy(
                normalize_template(self._template, old_key))
        new_key = self.size_combo.currentData()
        if new_key not in LABEL_SIZES:
            return
        self._size_key = new_key
        raw = self._work.get(new_key)
        self._template = (normalize_template(raw, new_key)
                          if raw is not None else default_template(new_key))
        self._apply_size_limits()
        self._selected = 0 if self._template.get('elements') else -1
        self._rebuild_list()
        self._select_element(self._selected, update_preview=True)

    def _on_accept(self):
        self._work[self._size_key] = copy.deepcopy(
            normalize_template(self._template, self._size_key))
        self._result_templates = clean_templates(self._work)
        self.accept()

    def get_templates(self) -> dict:
        return copy.deepcopy(self._result_templates)
