# ui/cart_window.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QWidget, QFrame, QMessageBox, QSpinBox,
    QAbstractSpinBox,
)
from PyQt5.QtCore import Qt, QSize

import settings
import local_db
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette


class CartWindow(QDialog):
    def __init__(self, parent, cart_data, establishment,
                 print_callback, print_batch_callback, sync_callback=None):
        super().__init__(parent)
        self.cart_data = cart_data
        self.establishment = establishment
        self.print_callback = print_callback
        self.print_batch_callback = print_batch_callback
        self.sync_callback = sync_callback

        self._colors = current_palette()
        self._scale = settings.get_ui_scale(settings.load_config())
        self.setStyleSheet(current_qss())
        self.setWindowTitle(f"Корзина — {establishment['name']}")
        self.resize(760, 640)

        self._build_ui()

    def _px(self, value):
        return int(round(value * self._scale))

    def _build_ui(self):
        c = self._colors
        layout = QVBoxLayout(self)
        layout.setContentsMargins(self._px(20), self._px(20),
                                  self._px(20), self._px(20))
        layout.setSpacing(self._px(12))

        header = QHBoxLayout()
        header.setSpacing(self._px(10))
        ic = QLabel()
        ic.setPixmap(pixmap('shopping-cart', c['accent_text'], self._px(26)))
        ic.setFixedSize(self._px(26), self._px(26))
        header.addWidget(ic)
        title = QLabel(f"Корзина — {self.establishment['name']}")
        title.setProperty('class', 'title')
        header.addWidget(title, 1)
        layout.addLayout(header)

        self.subtitle = QLabel()
        self.subtitle.setProperty('class', 'subtitle')
        layout.addWidget(self.subtitle)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.inner = QWidget()
        self.inner_layout = QVBoxLayout(self.inner)
        self.inner_layout.setSpacing(8)
        self.scroll.setWidget(self.inner)
        layout.addWidget(self.scroll, 1)

        # Кнопки
        btn_row = QHBoxLayout()

        btn_row.setSpacing(self._px(8))
        action_sz = QSize(self._px(18), self._px(18))

        # Синхронизация корзины с сервером
        self.sync_btn = QPushButton(' Синхронизировать с сервером')
        self.sync_btn.setProperty('class', 'secondary')
        self.sync_btn.setIcon(icon('refresh', c['text'], self._px(18)))
        self.sync_btn.setIconSize(action_sz)
        self.sync_btn.setCursor(Qt.PointingHandCursor)
        self.sync_btn.setMinimumHeight(self._px(44))
        self.sync_btn.clicked.connect(self._sync_from_server)
        btn_row.addWidget(self.sync_btn)

        clear_btn = QPushButton(' Очистить')
        clear_btn.setProperty('class', 'danger')
        clear_btn.setIcon(icon('trash', '#ffffff', self._px(18)))
        clear_btn.setIconSize(action_sz)
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.setMinimumHeight(self._px(44))
        clear_btn.clicked.connect(self._clear_cart)
        btn_row.addWidget(clear_btn)

        btn_row.addStretch()

        close_btn = QPushButton('Закрыть')
        close_btn.setProperty('class', 'secondary')
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setMinimumHeight(self._px(44))
        close_btn.clicked.connect(self.reject)
        btn_row.addWidget(close_btn)

        self.print_all_btn = QPushButton(' Печать всех')
        self.print_all_btn.setProperty('class', 'success')
        self.print_all_btn.setIcon(icon('printer', '#ffffff', self._px(18)))
        self.print_all_btn.setIconSize(action_sz)
        self.print_all_btn.setCursor(Qt.PointingHandCursor)
        self.print_all_btn.setMinimumHeight(self._px(44))
        self.print_all_btn.clicked.connect(self._print_all)
        btn_row.addWidget(self.print_all_btn)

        layout.addLayout(btn_row)

        self._reload()

    # ---------- Список ----------

    def _reload(self):
        """Перечитывает корзину из БД и перерисовывает список."""
        items = local_db.get_cart(self.establishment['id'])
        total = sum(i['quantity'] for i in items)
        self.cart_data = {
            'items': items,
            'total_count': total,
            'unique_count': len(items),
        }

        self.subtitle.setText(
            f"Всего: {total} шт. ({len(items)} видов)"
        )
        self.print_all_btn.setEnabled(total > 0)

        self.inner.setUpdatesEnabled(False)
        try:
            while self.inner_layout.count():
                child = self.inner_layout.takeAt(0)
                w = child.widget()
                if w is not None:
                    w.setParent(None)
                    w.deleteLater()

            if not items:
                empty = QLabel('Корзина пуста')
                empty.setAlignment(Qt.AlignCenter)
                empty.setProperty('class', 'empty')
                self.inner_layout.addWidget(empty)
            else:
                for item in items:
                    self.inner_layout.addWidget(self._build_item(item))

            self.inner_layout.addStretch()
        finally:
            self.inner.setUpdatesEnabled(True)

    def _build_item(self, item):
        c = self._colors
        f = QFrame()
        f.setProperty('class', 'cart-item')
        lay = QHBoxLayout(f)
        lay.setContentsMargins(self._px(14), self._px(10),
                               self._px(14), self._px(10))
        lay.setSpacing(self._px(10))

        left = QVBoxLayout()
        left.setSpacing(self._px(3))
        name = QLabel(item['name'])
        name.setProperty('class', 'item-title')
        name.setWordWrap(True)
        left.addWidget(name)

        meta_parts = [p for p in (item.get('storage_temperature', ''),
                                  item.get('storage_period_text', '')) if p]
        if meta_parts:
            meta = QLabel('  •  '.join(meta_parts))
            meta.setProperty('class', 'card-meta')
            left.addWidget(meta)
        lay.addLayout(left, 1)

        # Количество: [-] [N] [+]
        stepper = QHBoxLayout()
        stepper.setContentsMargins(0, 0, 0, 0)
        stepper.setSpacing(self._px(4))

        minus = QPushButton()
        minus.setProperty('class', 'step-btn')
        minus.setIcon(icon('minus', c['text'], self._px(16)))
        minus.setIconSize(QSize(self._px(16), self._px(16)))
        minus.setCursor(Qt.PointingHandCursor)
        minus.setToolTip('Уменьшить количество')
        stepper.addWidget(minus)

        qty = QSpinBox()
        qty.setRange(0, 999)
        qty.setValue(int(item['quantity']))
        qty.setAlignment(Qt.AlignCenter)
        qty.setButtonSymbols(QAbstractSpinBox.NoButtons)
        qty.setProperty('noButtons', True)
        qty.setFixedWidth(self._px(56))
        qty.setMinimumHeight(self._px(40))
        qty.valueChanged.connect(
            lambda val, it=item: self._on_quantity_changed(it, val)
        )
        stepper.addWidget(qty)

        plus = QPushButton()
        plus.setProperty('class', 'step-btn')
        plus.setIcon(icon('plus', c['text'], self._px(16)))
        plus.setIconSize(QSize(self._px(16), self._px(16)))
        plus.setCursor(Qt.PointingHandCursor)
        plus.setToolTip('Увеличить количество')
        stepper.addWidget(plus)

        minus.clicked.connect(qty.stepDown)
        plus.clicked.connect(qty.stepUp)
        lay.addLayout(stepper)

        # Печать одной позиции (все штуки)
        print_btn = QPushButton(' Печать')
        print_btn.setProperty('class', 'success')
        print_btn.setIcon(icon('printer', '#ffffff', self._px(17)))
        print_btn.setIconSize(QSize(self._px(17), self._px(17)))
        print_btn.setMinimumHeight(self._px(44))
        print_btn.setCursor(Qt.PointingHandCursor)
        print_btn.clicked.connect(lambda: self._print_one(item))
        lay.addWidget(print_btn)

        # Удалить
        del_btn = QPushButton()
        del_btn.setProperty('class', 'icon-btn')
        del_btn.setIcon(icon('trash', c['danger_text'], self._px(19)))
        del_btn.setIconSize(QSize(self._px(19), self._px(19)))
        del_btn.setToolTip('Удалить из корзины')
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda: self._remove_item(item['id']))
        lay.addWidget(del_btn)

        return f

    # ---------- Действия ----------

    def _refresh_totals(self):
        items = self.cart_data.get('items', [])
        total = sum(i['quantity'] for i in items)
        self.cart_data['total_count'] = total
        self.cart_data['unique_count'] = len(items)
        self.subtitle.setText(f"Всего: {total} шт. ({len(items)} видов)")
        self.print_all_btn.setEnabled(total > 0)

    def _on_quantity_changed(self, item, value):
        local_db.cart_update_quantity(item['id'], value)
        if value <= 0:
            # Позиция удалена из БД — перерисовываем список
            self._reload()
            return
        item['quantity'] = value
        self._refresh_totals()

    def _remove_item(self, item_id):
        local_db.cart_remove(item_id)
        self._reload()

    def _clear_cart(self):
        if not self.cart_data.get('items'):
            return
        reply = QMessageBox.question(
            self, 'Очистить корзину?',
            'Удалить все позиции из корзины?',
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            local_db.cart_clear(self.establishment['id'])
            self._reload()

    def _print_one(self, item):
        quantity = int(item.get('quantity') or 0)
        if quantity <= 0:
            return
        label = self._cart_item_to_label(item)
        # Печатаем пачкой (с паузой между этикетками и одним окном ошибки)
        self.print_batch_callback([label] * quantity)

    def _print_all(self):
        items = self.cart_data.get('items', [])
        if not items:
            QMessageBox.information(self, 'Корзина пуста', 'Нечего печатать')
            return

        labels = []
        for item in items:
            quantity = int(item.get('quantity') or 0)
            if quantity <= 0:
                continue
            label = self._cart_item_to_label(item)
            labels.extend([label] * quantity)

        if labels:
            self.print_batch_callback(labels)

    def _cart_item_to_label(self, item):
        return {
            'id': item.get('label_id'),
            'name': item['name'],
            'storage_temperature': item.get('storage_temperature', ''),
            'storage_period_text': item.get('storage_period_text', ''),
            'storage_duration': item.get('storage_duration') or 0,
            'duration_unit': item.get('duration_unit') or 'hours',
            'marked_by': item.get('marked_by', ''),
        }

    def _sync_from_server(self):
        """Перезаписывает локальную корзину серверной."""
        reply = QMessageBox.question(
            self, 'Синхронизировать корзину?',
            'Локальные позиции будут удалены, корзина заменится той, '
            'что на сервере. Продолжить?',
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return

        if self.sync_callback is None:
            QMessageBox.warning(self, 'Недоступно',
                                'Синхронизация недоступна')
            return

        self.sync_btn.setEnabled(False)
        self.sync_btn.setText(' Синхронизация…')
        self.sync_callback(self._on_sync_done)

    def _on_sync_done(self, ok, count=0):
        self.sync_btn.setEnabled(True)
        self.sync_btn.setText(' Синхронизировать с сервером')
        if ok:
            self._reload()
