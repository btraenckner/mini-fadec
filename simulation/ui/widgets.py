"""Shared native controls, filterable table model and workspace layouts."""

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from simulation.ui.design import STATUS, T
from simulation.ui.theme import font, icon


def prop(widget, name, value):
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()


def label(text="", kind="", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setProperty("kind", kind)
    w.setWordWrap(wrap)
    if kind in ("mono", "metric", "secondary") or wrap:
        w.setTextInteractionFlags(Qt.TextSelectableByMouse)
        w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return w


def state(w, text):
    w.setText(text.replace("_", " "))
    color = STATUS.get(text, (T.muted, None))[0]
    prop(
        w,
        "tone",
        {T.error: "bad", T.success: "good", T.warning: "warn", T.info: "info"}.get(
            color, "soft"
        ),
    )


def button(text, callback: Callable, glyph="", kind="", hint=""):
    w = QPushButton(text)
    w.setProperty("kind", kind)
    w.setToolTip(hint or text)
    if glyph:
        w.setIcon(
            icon(
                glyph,
                T.background
                if kind == "primary"
                else T.error
                if kind == "danger"
                else T.accent,
            )
        )
    w.clicked.connect(lambda _: callback())
    return w


def combo(name, choices=()):
    box = QComboBox()
    box.setAccessibleName(name)
    box.setToolTip(name)
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    box.setMaxVisibleItems(16)
    for choice in choices:
        title, value = choice if isinstance(choice, tuple) else (choice, choice)
        box.addItem(title, value)
        box.setItemData(box.count() - 1, title, Qt.ToolTipRole)
    return box


def select(box, data):
    blocked = box.blockSignals(True)
    box.setCurrentIndex(box.findData(data))
    box.blockSignals(blocked)


def layout(parent=None, *, horizontal=False, margin=0, gap=T.unit * 2):
    box = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    box.setContentsMargins(margin, margin, margin, margin)
    box.setSpacing(gap)
    return box


def row(*items):
    box = layout(horizontal=True)
    for w in items:
        if w is None:
            box.addStretch()
        elif isinstance(w, tuple):
            box.addWidget(*w)
        else:
            box.addWidget(w)
    return box


def panel(title=""):
    w = QFrame()
    w.setProperty("panel", True)
    box = layout(w, margin=T.inset)
    if title:
        box.addWidget(label(title.upper(), "caption"))
    return w, box


def scroll(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(widget)
    area.setFrameShape(QFrame.NoFrame)
    return area


def split(widgets, sizes, vertical=False):
    s = QSplitter(Qt.Vertical if vertical else Qt.Horizontal)
    s.setHandleWidth(T.unit)
    s.setChildrenCollapsible(False)
    for widget in widgets:
        s.addWidget(widget)
    s.setSizes(sizes)
    return s


class Page(QWidget):
    def __init__(self, title):
        super().__init__()
        self.body = layout(self, margin=T.gutter, gap=T.inset)
        self.top = row(label(title, "title"), None)
        self.body.addLayout(self.top)


def display(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, (tuple, list)):
        return ", ".join(map(str, value)) or "—"
    return str(value)


class Rows(QAbstractTableModel):
    """Read-only backend records with optional check state keyed by stable IDs."""

    def __init__(self, columns, mono, parent, check_key=""):
        super().__init__(parent)
        self.columns = columns
        self.rows = []
        self.check_key = check_key
        self.checked: set[str] = set()
        self.technical = set(mono)
        self.fixed = font(True, T.small)
        self.labels = font(False, T.small, True)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.columns[section][1]

    def flags(self, index):
        flags = super().flags(index)
        if self.check_key and index.isValid() and index.column() == 0:
            flags |= Qt.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.CheckStateRole or not self.flags(index) & Qt.ItemIsUserCheckable:
            return False
        key = self.rows[index.row()][self.check_key]
        if Qt.CheckState(value) == Qt.Checked:
            self.checked.add(key)
        else:
            self.checked.discard(key)
        self.dataChanged.emit(index, index, [role])
        return True

    def check_only(self, keys):
        self.checked = set(keys)
        if self.rows:
            self.dataChanged.emit(
                self.index(0, 0), self.index(len(self.rows) - 1, 0), [Qt.CheckStateRole]
            )

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        field = self.columns[index.column()][0]
        if role == Qt.CheckStateRole and self.check_key and index.column() == 0:
            key = self.rows[index.row()][self.check_key]
            return Qt.Checked if key in self.checked else Qt.Unchecked
        v = self.rows[index.row()].get(field)
        key = v if isinstance(v, str) and v in STATUS else None
        if role == Qt.DisplayRole:
            return key.replace("_", " ") if key else display(v)
        if role == Qt.ToolTipRole:
            return str(v) if v is not None else "Unavailable"
        if role == Qt.UserRole:
            return v if type(v) in (float, int) else display(v)
        if key and role == Qt.ForegroundRole:
            return QColor(STATUS[key][0])
        if key and role == Qt.DecorationRole:
            return icon(STATUS[key][1], STATUS[key][0])
        if role == Qt.FontRole:
            if key:
                return self.labels
            if field in self.technical or type(v) in (float, int):
                return self.fixed

    def update_values(self, records):
        """Refresh a fixed set of fields without resetting sort or selection."""
        if len(self.rows) != len(records):
            self.replace(records)
        elif records:
            self.rows = records
            self.dataChanged.emit(
                self.index(0, 0), self.index(len(records) - 1, self.columnCount() - 1)
            )

    def replace(self, rows):
        self.beginResetModel()
        self.rows = list(rows)
        if self.check_key:
            self.checked.intersection_update(row[self.check_key] for row in self.rows)
        self.endResetModel()


class Filter(QSortFilterProxyModel):
    column = ""
    value = ""

    def filterAcceptsRow(self, index, parent):
        row = self.sourceModel().rows[index]
        if self.value and row.get(self.column) != self.value:
            return False
        if (
            row.get("_search")
            and self.filterRegularExpression().match(row["_search"]).hasMatch()
        ):
            return True
        return super().filterAcceptsRow(index, parent)


class Table(QWidget):
    changed = Signal(object)
    activated = Signal(object)

    def __init__(
        self,
        columns,
        *,
        mono=(),
        search="",
        filter_key="",
        empty="No records yet",
        check_key="",
    ):
        super().__init__()
        self.empty_message = empty
        box = layout(self)
        self.model = Rows(columns, mono, self, check_key)
        self.proxy = Filter(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.proxy.setSortRole(Qt.UserRole)
        self.proxy.column = filter_key
        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setAccessibleName(search or columns[0][1])
        self.view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.view.setSelectionMode(
            QAbstractItemView.ExtendedSelection
            if check_key
            else QAbstractItemView.SingleSelection
        )
        self.view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.view.setShowGrid(False)
        self.view.setWordWrap(False)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setDefaultSectionSize(T.row)
        self.view.horizontalHeader().setMinimumHeight(T.row)
        self.view.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.horizontalHeader().setSortIndicatorClearable(True)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(-1, Qt.AscendingOrder)
        for i, (_, _, width) in enumerate(columns):
            self.view.setColumnWidth(i, width)
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText(search)
        self.query.setAccessibleName(search)
        self.filter = combo("Filter by " + filter_key)
        self.filter.setMinimumWidth(T.control * 5)
        self.filter.setMaximumWidth(T.sidebar)
        self.count = label("", "caption")
        if search:
            box.addLayout(row((self.query, 1), self.filter, self.count))
            self.filter.setVisible(bool(filter_key))
            self.query.textChanged.connect(self.refresh)
            self.filter.currentIndexChanged.connect(self.refresh)
        self.empty = label(empty, "secondary", True)
        self.empty.setAlignment(Qt.AlignCenter)
        box.addWidget(self.view, 1)
        box.addWidget(self.empty, 1)
        self.view.selectionModel().currentRowChanged.connect(
            lambda *_: self.changed.emit(self.current())
        )
        self.view.activated.connect(lambda _: self.activated.emit(self.current()))
        self.view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self.menu)
        self.view.installEventFilter(self)
        self.replace([])

    def eventFilter(self, obj, event):
        if event.type() == event.Type.KeyPress and event.matches(QKeySequence.Copy):
            self.copy()
            return True
        return super().eventFilter(obj, event)

    def menu(self, point):
        index = self.view.indexAt(point)
        if not index.isValid():
            return
        self.view.setCurrentIndex(index)
        menu = QMenu()
        menu.addAction("Copy value", self.copy)
        menu.addAction("Copy row", lambda: self.copy(True))
        menu.exec(self.view.viewport().mapToGlobal(point))

    def copy(self, whole=False):
        idx = self.view.currentIndex()
        if idx.isValid():
            value = self.model.rows[self.proxy.mapToSource(idx).row()]
            keys = self.model.columns if whole else [self.model.columns[idx.column()]]
            QApplication.clipboard().setText(
                "\t".join(str(value.get(key, "")) for key, *_ in keys)
            )

    def current(self) -> dict[str, Any]:
        index = self.proxy.mapToSource(self.view.currentIndex())
        return self.model.rows[index.row()] if index.isValid() else {}

    def choose(self, key, value):
        self.query.clear()
        if self.filter.count():
            self.filter.setCurrentIndex(0)
        for i, record in enumerate(self.model.rows):
            if record.get(key) == value:
                index = self.proxy.mapFromSource(self.model.index(i, 0))
                self.view.setCurrentIndex(index)
                self.view.scrollTo(index, QAbstractItemView.EnsureVisible)
                return True
        return False

    def update_values(self, records):
        self.model.update_values(records)
        if self.proxy.rowCount() != self.model.rowCount() or self.empty.isVisible():
            self.refresh()
        else:
            self.count.setText(f"{self.proxy.rowCount()} / {self.model.rowCount()}")
            self.empty.hide()
            self.view.show()

    def refresh(self, *_):
        self.proxy.value = self.filter.currentData() or ""
        self.proxy.setFilterFixedString(
            self.query.text().strip().replace("_", " ")
            if self.query.text().upper() in STATUS
            else self.query.text().strip()
        )
        self.proxy.invalidateFilter()
        count = self.proxy.rowCount()
        self.count.setText(f"{count} / {self.model.rowCount()}")
        self.empty.setText(
            "No matching rows. Clear the filters."
            if self.model.rows
            else self.empty_message
        )
        self.empty.setVisible(not count)
        self.view.setVisible(bool(count))
        if count and not self.view.currentIndex().isValid():
            self.view.setCurrentIndex(self.proxy.index(0, 0))
        elif not count:
            self.changed.emit({})

    def replace(self, records):
        self.model.replace(records)
        if self.proxy.column:
            previous = self.filter.currentData()
            self.filter.blockSignals(True)
            self.filter.clear()
            self.filter.addItem("All states", "")
            for value in sorted(
                {
                    r[self.proxy.column]
                    for r in self.model.rows
                    if r.get(self.proxy.column)
                }
            ):
                self.filter.addItem(value.replace("_", " "), value)
            self.filter.setCurrentIndex(max(0, self.filter.findData(previous)))
            self.filter.blockSignals(False)
        self.refresh()
