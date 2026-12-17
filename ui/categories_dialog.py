# ui/categories_dialog.py
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QWidget, QFrame, QMessageBox, QInputDialog,
    QColorDialog
)
from PyQt5.QtCore import Qt, QSize

import settings
import local_db
from api_client import ApiError
from ui.icons import icon, pixmap
from ui.styles import current_qss, current_palette


class CategoriesDialog(QDialog):
    def __init__(self, parent, api, establishment):
        super().__init__(parent)
        self.api = api
        self.est = establishment
        self.est_id = establishment['id']
        self._colors = current_palette()
        self._scale = settings.get_ui_scale(settings.load_config())

        self.setWindowTitle(f'Категории — {establishment["name"]}')
        self.setStyleSheet(current_qss())
        self.resize(self._px(660), self._px(660))

        self._build_ui()
        self._reload()

    def _px(self, value):
        return int(round(value * self._scale))

    def _build_ui(self):
        c = self._colors
        px = self._px
        layout = QVBoxLayout(self)
        layout.setContentsMargins(px(20), px(20), px(20), px(20))
        layout.setSpacing(px(12))

        header = QHBoxLayout()
        header.setSpacing(px(10))
        ic = QLabel()
        ic.setPixmap(pixmap('tag', c['accent_text'], px(24)))
        ic.setFixedSize(px(24), px(24))
        header.addWidget(ic)
        title = QLabel(f'Категории — {self.est["name"]}')
        title.setProperty('class', 'title')
        header.addWidget(title, 1)
        layout.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.inner = QWidget()
        self.inner_layout = QVBoxLayout(self.inner)
        self.inner_layout.setSpacing(px(8))
        self.scroll.setWidget(self.inner)
        layout.addWidget(self.scroll, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(px(8))
        add_btn = QPushButton(' Добавить')
        add_btn.setProperty('class', 'success')
        add_btn.setIcon(icon('plus', '#ffffff', px(18)))
        add_btn.setIconSize(QSize(px(18), px(18)))
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.setMinimumHeight(px(44))
        add_btn.clicked.connect(self._add_category)
        btn_row.addWidget(add_btn)

        btn_row.addStretch()

        close_btn = QPushButton('Закрыть')
        close_btn.setProperty('class', 'secondary')
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setMinimumHeight(px(44))
        close_btn.setMinimumWidth(px(110))
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)

    def _reload(self):
        cats = local_db.get_categories(self.est_id)

        while self.inner_layout.count():
            child = self.inner_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not cats:
            empty = QLabel('Категорий нет')
            empty.setAlignment(Qt.AlignCenter)
            empty.setProperty('class', 'empty')
            self.inner_layout.addWidget(empty)
        else:
            for c in cats:
                self.inner_layout.addWidget(self._build_item(c))

        self.inner_layout.addStretch()

    def _build_item(self, cat):
        c = self._colors
        px = self._px
        f = QFrame()
        f.setProperty('class', 'cart-item')
        lay = QHBoxLayout(f)
        lay.setContentsMargins(px(14), px(10), px(14), px(10))
        lay.setSpacing(px(8))

        color_dot = QLabel()
        dot_sz = px(18)
        color_dot.setFixedSize(dot_sz, dot_sz)
        color_dot.setStyleSheet(
            f'background: {cat.get("color") or c["text_muted"]}; '
            f'border-radius: {dot_sz // 2}px;'
        )
        lay.addWidget(color_dot)

        active = bool(cat.get('is_active'))
        left = QVBoxLayout()
        name = QLabel(cat['name'])
        name.setProperty('class', 'item-title')
        if not active:
            name.setStyleSheet(f"color: {c['text_muted']};")
        left.addWidget(name)
        lay.addLayout(left, 1)

        status = QLabel('Активна' if active else 'Выкл.')
        status.setProperty('class', 'status-badge')
        status.setAlignment(Qt.AlignCenter)
        status.setMinimumWidth(px(86))
        if active:
            status.setStyleSheet(
                f"background: {c['success']}; color: #ffffff; "
                f"padding: {px(3)}px {px(10)}px; border-radius: {px(10)}px;")
        else:
            status.setStyleSheet(
                f"background: {c['border_strong']}; color: {c['text']}; "
                f"padding: {px(3)}px {px(10)}px; border-radius: {px(10)}px;")
        lay.addWidget(status)

        icon_sz = QSize(px(19), px(19))

        toggle_btn = QPushButton()
        toggle_btn.setProperty('class', 'icon-btn')
        toggle_btn.setIcon(icon('pause' if active else 'play',
                                c['text'], px(19)))
        toggle_btn.setIconSize(icon_sz)
        toggle_btn.setToolTip('Отключить' if active else 'Включить')
        toggle_btn.setCursor(Qt.PointingHandCursor)
        toggle_btn.clicked.connect(lambda: self._toggle(cat))
        lay.addWidget(toggle_btn)

        edit_btn = QPushButton()
        edit_btn.setProperty('class', 'icon-btn')
        edit_btn.setIcon(icon('edit', c['text'], px(19)))
        edit_btn.setIconSize(icon_sz)
        edit_btn.setToolTip('Редактировать')
        edit_btn.setCursor(Qt.PointingHandCursor)
        edit_btn.clicked.connect(lambda: self._edit(cat))
        lay.addWidget(edit_btn)

        del_btn = QPushButton()
        del_btn.setProperty('class', 'icon-btn')
        del_btn.setIcon(icon('trash', c['danger_text'], px(19)))
        del_btn.setIconSize(icon_sz)
        del_btn.setToolTip('Удалить')
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda: self._delete(cat))
        lay.addWidget(del_btn)

        return f

    # ---------- Действия ----------

    def _add_category(self):
        name, ok = QInputDialog.getText(self, 'Новая категория', 'Название:')
        if not ok or not name.strip():
            return
        color = QColorDialog.getColor()
        color_hex = color.name() if color.isValid() else '#6c757d'

        try:
            self.api.category_create(self.est_id, name.strip(), color_hex, 0)
        except ApiError as e:
            QMessageBox.warning(self, 'Ошибка', str(e))
            return
        self._sync_local()
        self._reload()

    def _edit(self, cat):
        name, ok = QInputDialog.getText(
            self, 'Изменить название', 'Название:', text=cat['name']
        )
        if not ok or not name.strip():
            return

        color = QColorDialog.getColor()
        color_hex = color.name() if color.isValid() else cat['color']

        try:
            self.api.category_update(self.est_id, cat['id'], name.strip(),
                                     color_hex, cat.get('order_num', 0))
        except ApiError as e:
            QMessageBox.warning(self, 'Ошибка', str(e))
            return
        self._sync_local()
        self._reload()

    def _delete(self, cat):
        reply = QMessageBox.question(
            self, 'Удалить категорию?',
            f'Удалить "{cat["name"]}"?\n'
            f'У всех маркировок этой категории категория будет снята.',
            QMessageBox.Yes | QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        try:
            self.api.category_delete(self.est_id, cat['id'])
        except ApiError as e:
            QMessageBox.warning(self, 'Ошибка', str(e))
            return
        self._sync_local()
        self._reload()

    def _toggle(self, cat):
        try:
            self.api.category_toggle(self.est_id, cat['id'])
        except ApiError as e:
            QMessageBox.warning(self, 'Ошибка', str(e))
            return
        self._sync_local()
        self._reload()

    def _sync_local(self):
        try:
            data = self.api.categories(self.est_id)
            local_db.save_categories(self.est_id, data['categories'])
            return True
        except ApiError as e:
            QMessageBox.warning(
                self, 'Обновление списка',
                f'Операция выполнена, но список не обновился: {e}')
            return False