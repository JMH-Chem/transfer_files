"""새 화면(일반 사용자용)에 쓰는 화면 부품."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QModelIndex, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from ..core.utils import human_size
from . import theme
from .actions import kind_icon


def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def button(text: str, kind: str = "Secondary", icon_name: str | None = None, icon_color: str | None = None) -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(kind)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        color = icon_color or ("#FFFFFF" if kind == "Primary" else theme.PRIMARY)
        widget.setIcon(theme.icon(icon_name, color))
        widget.setIconSize(QSize(18, 18))
    return widget


def repolish(widget: QWidget) -> None:
    """속성(property)을 바꾼 뒤 모양(QSS)을 다시 적용한다."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def _paths_from(event) -> list[str]:
    return [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]


# ---------------------------------------------------------------- 끌어다 놓기 영역

class DropZone(QFrame):
    filesDropped = Signal(list)
    browseClicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(250)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 28, 24, 28)
        lay.setSpacing(10)
        lay.addStretch(1)
        art = QLabel()
        art.setPixmap(theme.pixmap("upload", 52, theme.PRIMARY, 1.6))
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(art)
        title = label("여기에 파일을 끌어다 놓으세요", "h2")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        sub = label("동영상 · 음성 · 사진 · PDF · Word · 한글 · 엑셀 · CSV — 여러 개를 한 번에 넣어도 돼요", "muted")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(sub)
        row = QHBoxLayout()
        row.addStretch(1)
        self.browse = button("파일 고르기", "Primary", "plus")
        self.browse.clicked.connect(self.browseClicked)
        row.addWidget(self.browse)
        row.addStretch(1)
        lay.addSpacing(6)
        lay.addLayout(row)
        lay.addStretch(1)

    def _set_dragging(self, on: bool) -> None:
        self.setProperty("dragging", on)
        repolish(self)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._set_dragging(True)

    def dragLeaveEvent(self, event) -> None:
        self._set_dragging(False)

    def dropEvent(self, event) -> None:
        self._set_dragging(False)
        paths = _paths_from(event)
        if paths:
            event.acceptProposedAction()
            self.filesDropped.emit(paths)


# ---------------------------------------------------------------- 할 일 카드

class ActionCard(QPushButton):
    """아이콘 + 제목 + 한 줄 설명. 누르면 선택(파란 테두리). 쓸 수 없으면 흐리게 + 이유."""

    def __init__(self, title: str, desc: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ActionCard")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.icon_name = icon_name
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        self.badge = QLabel()
        self.badge.setObjectName("CardIcon")
        self.badge.setFixedSize(42, 42)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setPixmap(theme.pixmap(icon_name, 22))
        lay.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        self.title = QLabel(title)
        self.title.setObjectName("CardTitle")
        self.desc = QLabel(desc)
        self.desc.setObjectName("CardDesc")
        self.desc.setWordWrap(True)
        texts.addWidget(self.title)
        texts.addWidget(self.desc)
        texts.addStretch(1)
        lay.addLayout(texts, 1)
        for child in (self.badge, self.title, self.desc):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setMinimumHeight(86)

    def set_unavailable(self, reason: str) -> None:
        self.setEnabled(False)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.badge.setPixmap(theme.pixmap(self.icon_name, 22, theme.FAINT))
        self.desc.setText(reason)
        self.desc.setProperty("warn", True)
        repolish(self.desc)
        self.setToolTip(reason)


# ---------------------------------------------------------------- 알약 버튼 (하나 고르기)

class Pills(QWidget):
    changed = Signal(int)

    def __init__(self, labels: list[str], current: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, text in enumerate(labels):
            pill = QPushButton(text)
            pill.setObjectName("Pill")
            pill.setCheckable(True)
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.setChecked(i == current)
            self.group.addButton(pill, i)
            lay.addWidget(pill)
        lay.addStretch(1)
        self.group.idClicked.connect(self.changed)

    def index(self) -> int:
        return self.group.checkedId()


# ---------------------------------------------------------------- 파일 목록

ROLE_PATH = Qt.ItemDataRole.UserRole
ROLE_OFF = Qt.ItemDataRole.UserRole + 1    # 이 작업에 쓸 수 없는 파일이면 그 이유
ROLE_SIZE = Qt.ItemDataRole.UserRole + 2


class _FileDelegate(QStyledItemDelegate):
    """한 줄: [종류 아이콘] 이름 ……… 크기  ✕ (끌어서 순서를 바꿔도 줄 모양이 유지되도록 직접 그린다)"""

    remove = Signal(int)
    ROW = 44

    def sizeHint(self, option, index) -> QSize:
        return QSize(0, self.ROW)

    def _x_rect(self, rect: QRect) -> QRect:
        return QRect(rect.right() - 34, rect.top() + (rect.height() - 24) // 2, 24, 24)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect.adjusted(2, 2, -2, -2)
        off = bool(index.data(ROLE_OFF))
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.PRIMARY_SOFT if selected else "#F6F8FB"))
            painter.drawRoundedRect(rect, 8, 8)
        path = Path(index.data(ROLE_PATH))
        color = theme.FAINT if off else theme.PRIMARY
        icon_rect = QRect(rect.left() + 10, rect.top() + (rect.height() - 20) // 2, 20, 20)
        painter.drawPixmap(icon_rect, theme.pixmap(kind_icon(path), 20, color))
        x_rect = self._x_rect(option.rect)
        if hovered or selected:
            painter.drawPixmap(x_rect.adjusted(4, 4, -4, -4), theme.pixmap("x", 16, theme.MUTED, 2.0))
        right = x_rect.left() - 8
        small = QFont(option.font)
        small.setPixelSize(12)
        side = index.data(ROLE_OFF) or index.data(ROLE_SIZE) or ""
        side_w = QFontMetrics(small).horizontalAdvance(side) + 4
        painter.setFont(small)
        painter.setPen(QColor(theme.WARNING if off else theme.MUTED))
        painter.drawText(QRect(right - side_w, rect.top(), side_w, rect.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, side)
        name_rect = QRect(icon_rect.right() + 10, rect.top(), right - side_w - icon_rect.right() - 18, rect.height())
        painter.setFont(option.font)
        painter.setPen(QColor(theme.FAINT if off else theme.TEXT))
        name = QFontMetrics(option.font).elidedText(path.name, Qt.TextElideMode.ElideMiddle, name_rect.width())
        painter.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        painter.restore()

    def editorEvent(self, event, model, option, index) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease and self._x_rect(option.rect).contains(event.position().toPoint()):
            self.remove.emit(index.row())
            return True
        return super().editorEvent(event, model, option, index)


class FileList(QListWidget):
    """넣은 파일 목록. ✕ 로 빼고, 합치는 작업일 때는 끌어서 순서를 바꾼다."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Files")
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.delegate = _FileDelegate(self)
        self.delegate.remove.connect(self._remove_row)
        self.setItemDelegate(self.delegate)
        self.model().rowsMoved.connect(lambda *_: self.changed.emit())
        self.set_reorderable(False)

    def set_reorderable(self, on: bool) -> None:
        self.setDragEnabled(on)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove if on
                             else QAbstractItemView.DragDropMode.NoDragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def set_files(self, files: list[Path]) -> None:
        self.clear()
        for path in files:
            item = QListWidgetItem()
            item.setData(ROLE_PATH, str(path))
            try:
                item.setData(ROLE_SIZE, human_size(path.stat().st_size))
            except OSError:
                item.setData(ROLE_SIZE, "")
            item.setToolTip(str(path))
            self.addItem(item)

    def paths(self) -> list[Path]:
        return [Path(self.item(i).data(ROLE_PATH)) for i in range(self.count())]

    def mark_unusable(self, usable: set[Path], reason: str = "이번엔 빠져요") -> None:
        for i in range(self.count()):
            item = self.item(i)
            off = Path(item.data(ROLE_PATH)) not in usable
            item.setData(ROLE_OFF, reason if off else "")
            item.setToolTip(f"{item.data(ROLE_PATH)}\n이 작업에는 쓸 수 없는 파일이라 빠져요" if off else item.data(ROLE_PATH))
        self.viewport().update()

    def _remove_row(self, row: int) -> None:
        self.takeItem(row)
        self.changed.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.selectedItems():
            for item in self.selectedItems():
                self.takeItem(self.row(item))
            self.changed.emit()
        else:
            super().keyPressEvent(event)


def clear_layout(layout) -> None:
    """줄·카드를 모두 지운다. 바로 숨기고 부모에서 떼어 내야 다음 화면에 이전 것이 남아 보이지 않는다."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()


class StatusRow(QWidget):
    """진행·결과 화면의 한 줄: [상태 아이콘] 제목 / 작은 설명 …… [버튼]."""

    ICONS = {"wait": ("clock", theme.FAINT), "run": ("play", theme.PRIMARY), "ok": ("check-circle", theme.SUCCESS),
             "fail": ("alert", theme.DANGER), "cancel": ("x", theme.FAINT)}

    def __init__(self, title: str, detail: str = "", state: str = "wait", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatusRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)
        self._lay = lay
        self.icon = QLabel()
        self.icon.setFixedSize(22, 22)
        lay.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.title = QLabel(title)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail = label(detail, "muted", wrap=True)
        texts.addWidget(self.title)
        texts.addWidget(self.detail)
        lay.addLayout(texts, 1)
        self.set_state(state, detail)

    def set_state(self, state: str, detail: str | None = None) -> None:
        name, color = self.ICONS[state]
        self.icon.setPixmap(theme.pixmap(name, 20, color))
        if detail is not None:
            self.detail.setText(detail)
            self.detail.setVisible(bool(detail))
        if state == "fail":
            self.detail.setProperty("role", "error")
            repolish(self.detail)

    def add_button(self, text: str, callback, icon_name: str | None = None) -> QPushButton:
        action = button(text, "Link", icon_name)
        action.clicked.connect(callback)
        self._lay.addWidget(action, 0, Qt.AlignmentFlag.AlignVCenter)
        return action


class RowList(QFrame):
    """StatusRow 를 위에서부터 쌓는 흰 상자 (넘치면 스크롤)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        from PySide6.QtWidgets import QScrollArea

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self.rows = QVBoxLayout(inner)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(0)
        self.rows.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def clear(self) -> None:
        clear_layout(self.rows)
        self.rows.addStretch(1)

    def add(self, row: StatusRow) -> StatusRow:
        self.rows.insertWidget(self.rows.count() - 1, row)
        return row


def separator() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.BORDER};")
    return line

