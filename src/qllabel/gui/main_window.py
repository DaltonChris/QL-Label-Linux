"""Main application window."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFontComboBox,
                               QFormLayout, QFrame, QGraphicsView, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton,
                               QScrollArea, QSizePolicy, QSplitter, QToolBar, QToolButton,
                               QVBoxLayout, QWidget)

from .. import __version__
from ..items import DEFAULTS, SCHEMA, LabelItem, LabelScene, encode_image_file
from ..media import DOTS_PER_MM, MEDIA, dots_to_mm, mm_to_dots
from ..model import Document
from ..printer import PrinterError, print_pages, query_status
from ..render import calibration_doc, render_rows
from ..settings import Settings
from . import icons, theme
from .dialogs import AboutDialog, PrintDialog, SettingsDialog, ShippingDialog
from .workers import FuncWorker

FILE_FILTER = "qllabel documents (*.qllabel);;All files (*)"
SHIP_FILTER = "Shipping labels (*.pdf *.png *.jpg *.jpeg *.bmp *.gif *.webp);;All files (*)"

KIND_NAMES = {"text": "Text", "qr": "QR code", "barcode": "Barcode", "shape": "Shape", "image": "Image"}
KIND_ICONS = {"text": "text", "qr": "qr", "barcode": "barcode", "shape": "shape", "image": "image"}

SCHEMA_MAP: Dict[str, Dict[str, tuple]] = {
    kind: {row[0]: row[1:] for row in rows} for kind, rows in SCHEMA.items()
}

# (section title, property keys) for the right-hand inspector.
PROPERTY_GROUPS = {
    "text": [
        ("CONTENT", ["text", "font", "size"]),
        ("LAYOUT", ["halign", "valign", "fit"]),
        ("STYLE", ["bold", "italic", "invert"]),
    ],
    "qr": [("CONTENT", ["data"]), ("OPTIONS", ["ec"])],
    "barcode": [("CONTENT", ["data"]), ("OPTIONS", ["symbology", "show_text"])],
    "shape": [("APPEARANCE", ["shape", "stroke_mm", "fill"])],
    "image": [("APPEARANCE", ["dither", "invert"])],
}

CHOICE_LABELS = {
    "halign": {"left": "Left", "center": "Center", "right": "Right"},
    "valign": {"top": "Top", "middle": "Middle", "bottom": "Bottom"},
    "shape": {"rect": "Rectangle", "ellipse": "Ellipse"},
    "symbology": {"code128": "Code 128", "code39": "Code 39", "ean13": "EAN-13",
                  "ean8": "EAN-8", "upca": "UPC-A", "itf": "ITF"},
    "ec": {"L": "L — 7%", "M": "M — 15%", "Q": "Q — 25%", "H": "H — 30%"},
}


# --------------------------------------------------------------------------- widgets
class ToolCard(QPushButton):
    """A large, friendly button in the left panel that adds an object."""

    def __init__(self, icon_name: str, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.setObjectName("toolCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(52)
        self.setToolTip(f"Add {title.lower()} to the label")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 7, 10, 7)
        lay.setSpacing(10)

        tile = QLabel()
        tile.setObjectName("toolIcon")
        tile.setFixedSize(34, 34)
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tile.setPixmap(icons.icon(icon_name, theme.COLORS["accent"], 18).pixmap(18, 18))
        tile.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(tile)

        text = QVBoxLayout()
        text.setSpacing(0)
        title_label = QLabel(title)
        title_label.setObjectName("toolTitle")
        sub = QLabel(subtitle)
        sub.setObjectName("toolSub")
        for label in (title_label, sub):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text.addWidget(title_label)
        text.addWidget(sub)
        lay.addLayout(text, 1)

        plus = QLabel()
        plus.setPixmap(icons.icon("plus", "#a8b5c7", 14).pixmap(14, 14))
        plus.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(plus)

        # The child layout reports a smaller minimum, so re-assert the card size.
        self.setFixedHeight(52)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        hint.setHeight(52)
        return hint

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        hint.setHeight(52)
        return hint


class InsertPanel(QFrame):
    """Left-hand toolbox: add objects and pick them from a layer list."""

    def __init__(self, on_insert, on_select, parent=None):
        super().__init__(parent)
        self.setObjectName("insertPanel")
        self.setMinimumWidth(210)
        self.setMaximumWidth(280)
        self._on_select = on_select
        self._items: List[LabelItem] = []
        self._syncing = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 16, 14, 14)
        lay.setSpacing(10)

        add = QLabel("ADD TO LABEL")
        add.setObjectName("sectionLabel")
        lay.addWidget(add)

        tools = [
            ("text", "Text", "Headlines and addresses"),
            ("qr", "QR code", "Links, orders, serials"),
            ("barcode", "Barcode", "Code 128, EAN, UPC, ITF"),
            ("shape", "Shape", "Rules, boxes and circles"),
            ("image", "Image", "Logos and artwork"),
        ]
        for kind, title, subtitle in tools:
            card = ToolCard(KIND_ICONS[kind], title, subtitle, self)
            card.clicked.connect(lambda _=False, k=kind: on_insert(k))
            lay.addWidget(card)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        lay.addSpacing(6)
        lay.addWidget(divider)
        lay.addSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(6)
        layers_title = QLabel("LABEL OBJECTS")
        layers_title.setObjectName("sectionLabel")
        header.addWidget(layers_title)
        header.addStretch(1)
        self.count_pill = QLabel("0")
        self.count_pill.setObjectName("countPill")
        header.addWidget(self.count_pill)
        lay.addLayout(header)

        self.layers = QListWidget()
        self.layers.setIconSize(QSize(17, 17))
        self.layers.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.layers.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.layers.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.layers.setMinimumHeight(150)
        self.layers.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.layers.itemSelectionChanged.connect(self._selection_changed)
        lay.addWidget(self.layers, 1)

        self.empty = QLabel("No objects yet.\nAdd one above to get started.")
        self.empty.setObjectName("muted")
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        lay.addWidget(self.empty, 1)

        tip = QFrame()
        tip.setObjectName("tipCard")
        tip_lay = QHBoxLayout(tip)
        tip_lay.setContentsMargins(10, 9, 10, 9)
        tip_lay.setSpacing(8)
        spark = QLabel()
        spark.setPixmap(icons.icon("sparkles", "#d97706", 16).pixmap(16, 16))
        spark.setAlignment(Qt.AlignmentFlag.AlignTop)
        tip_lay.addWidget(spark)
        tip_text = QLabel("Use {{field}} in any text and load a CSV in the Print dialog to batch print.")
        tip_text.setWordWrap(True)
        tip_text.setStyleSheet("color:#92400e; font-size:10px;")
        tip_lay.addWidget(tip_text, 1)
        lay.addWidget(tip)

    def refresh(self, items: List[LabelItem], selected: Optional[LabelItem]) -> None:
        self._items = list(reversed(items))          # topmost object first
        self._syncing = True
        self.layers.clear()
        for item in self._items:
            label = self._label_for(item)
            row = QListWidgetItem(icons.icon(KIND_ICONS[item.kind], theme.COLORS["text_soft"], 17),
                                  label)
            row.setToolTip(f"{KIND_NAMES[item.kind]} — {dots_to_mm(item.w):.1f} x {dots_to_mm(item.h):.1f} mm")
            self.layers.addItem(row)
            if item is selected:
                self.layers.setCurrentRow(self.layers.count() - 1)
        self._syncing = False
        self.layers.setVisible(bool(self._items))
        self.empty.setVisible(not self._items)
        self.count_pill.setText(str(len(self._items)))
        self.count_pill.setVisible(bool(self._items))

    def sync_selection(self, selected: Optional[LabelItem]) -> None:
        self._syncing = True
        self.layers.clearSelection()
        if selected is not None:
            for row, item in enumerate(self._items):
                if item is selected:
                    self.layers.setCurrentRow(row)
                    break
        self._syncing = False

    def _selection_changed(self) -> None:
        if self._syncing:
            return
        row = self.layers.currentRow()
        if 0 <= row < len(self._items):
            self._on_select(self._items[row])

    @staticmethod
    def _label_for(item: LabelItem) -> str:
        kind = KIND_NAMES[item.kind]
        if item.kind == "text":
            text = " ".join(str(item.raw.get("text", "")).split()) or "Empty text"
            return f"{text[:34]}{'…' if len(text) > 34 else ''}"
        if item.kind == "qr":
            data = str(item.raw.get("data", "")) or "Empty QR"
            return f"QR · {data[:30]}"
        if item.kind == "barcode":
            data = str(item.raw.get("data", "")) or "Empty barcode"
            return f"{str(item.raw.get('symbology', 'code128')).upper()} · {data[:24]}"
        if item.kind == "shape":
            shape = "Ellipse" if item.raw.get("shape") == "ellipse" else "Rectangle"
            return f"{shape} · {kind}"
        return kind


class PropertiesPanel(QWidget):
    """Edits the selected item: geometry in mm plus kind-specific properties."""

    def __init__(self, on_edit, parent=None):
        super().__init__(parent)
        self._on_edit = on_edit
        self.item: Optional[LabelItem] = None
        self._geo: Dict[str, QDoubleSpinBox] = {}
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(16, 16, 16, 16)
        self._lay.setSpacing(12)
        self._lay.setAlignment(Qt.AlignmentFlag.AlignTop)

        heading = QLabel("PROPERTIES")
        heading.setObjectName("sectionLabel")
        self._lay.addWidget(heading)

        self._form_host: Optional[QWidget] = None
        self.set_item(None)

    # ---------------------------------------------------------- construction
    def set_item(self, item: Optional[LabelItem]) -> None:
        self.item = item
        if self._form_host is not None:
            self._lay.removeWidget(self._form_host)
            self._form_host.hide()
            self._form_host.setParent(None)
            self._form_host.deleteLater()
        self._geo = {}
        self._form_host = QWidget()
        host_lay = QVBoxLayout(self._form_host)
        host_lay.setContentsMargins(0, 0, 0, 0)
        host_lay.setSpacing(12)
        host_lay.setAlignment(Qt.AlignmentFlag.AlignTop)

        if item is None:
            host_lay.addWidget(self._empty_state())
        else:
            host_lay.addWidget(self._header(item))
            host_lay.addWidget(self._geometry_card(item))
            for title, keys in PROPERTY_GROUPS[item.kind]:
                card = self._property_card(item, title, keys)
                if card is not None:
                    host_lay.addWidget(card)
            hint = QLabel("Drag to move · use the round blue handle to resize")
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            hint.setStyleSheet("font-size:10px; padding:2px 2px 0 2px;")
            host_lay.addWidget(hint)

        self._lay.addWidget(self._form_host)

    def _empty_state(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 24, 18, 20)
        lay.setSpacing(10)
        lay.setAlignment(Qt.AlignmentFlag.AlignTop)

        tile = QFrame()
        tile.setObjectName("iconTile")
        tile.setFixedSize(46, 46)
        tile_lay = QVBoxLayout(tile)
        tile_lay.setContentsMargins(0, 0, 0, 0)
        icon_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(icons.icon("cursor", theme.COLORS["accent"], 22).pixmap(22, 22))
        tile_lay.addWidget(icon_label)
        lay.addWidget(tile)

        title = QLabel("Nothing selected")
        title.setObjectName("panelTitle")
        lay.addWidget(title)

        body = QLabel("Pick an object on the canvas or in the label list to edit its content, "
                      "style and position.")
        body.setObjectName("muted")
        body.setWordWrap(True)
        body.setStyleSheet("line-height:1.4;")
        lay.addWidget(body)

        tip = QFrame()
        tip.setObjectName("infoCard")
        tip_lay = QHBoxLayout(tip)
        tip_lay.setContentsMargins(12, 11, 12, 11)
        tip_lay.setSpacing(9)
        spark = QLabel()
        spark.setPixmap(icons.icon("sparkles", theme.COLORS["accent"], 16).pixmap(16, 16))
        spark.setAlignment(Qt.AlignmentFlag.AlignTop)
        tip_lay.addWidget(spark)
        tip_text = QLabel("Batch tip — put {{name}} in a text object, then load a CSV in the Print dialog "
                          "to print one label per row.")
        tip_text.setWordWrap(True)
        tip_text.setStyleSheet("color:#1e40af; font-size:10px;")
        tip_lay.addWidget(tip_text, 1)
        lay.addWidget(tip)
        return card

    def _header(self, item: LabelItem) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        lay = QHBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(11)

        tile = QFrame()
        tile.setObjectName("iconTile")
        tile.setFixedSize(38, 38)
        tile_lay = QVBoxLayout(tile)
        tile_lay.setContentsMargins(0, 0, 0, 0)
        icon_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(icons.icon(KIND_ICONS[item.kind], theme.COLORS["accent"], 19).pixmap(19, 19))
        tile_lay.addWidget(icon_label)
        lay.addWidget(tile)

        text = QVBoxLayout()
        text.setSpacing(0)
        title = QLabel(KIND_NAMES[item.kind])
        title.setObjectName("panelTitle")
        sub = QLabel(f"{dots_to_mm(item.w):.1f} x {dots_to_mm(item.h):.1f} mm  ·  "
                     f"{dots_to_mm(item.pos().x()):.1f}, {dots_to_mm(item.pos().y()):.1f}")
        sub.setObjectName("muted")
        sub.setStyleSheet("font-size:10px;")
        text.addWidget(title)
        text.addWidget(sub)
        lay.addLayout(text, 1)

        pill = QLabel(item.kind.upper())
        pill.setObjectName("kindPill")
        lay.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
        return card

    def _geometry_card(self, item: LabelItem) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 13, 14, 14)
        lay.setSpacing(10)

        title = QLabel("POSITION & SIZE")
        title.setObjectName("sectionLabel")
        lay.addWidget(title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(9)
        grid.setVerticalSpacing(8)
        fields = (("x", "X", -300, 400, 0.2, " mm"), ("y", "Y", -300, 400, 0.2, " mm"),
                  ("w", "Width", 1, 400, 0.2, " mm"), ("h", "Height", 1, 400, 0.2, " mm"))
        for index, (key, label, lo, hi, step, suffix) in enumerate(fields):
            spin = QDoubleSpinBox()
            spin.setRange(lo, hi)
            spin.setDecimals(1)
            spin.setSingleStep(step)
            spin.setSuffix(suffix)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda v, k=key: self._geometry_edited(k, v))
            self._geo[key] = spin
            grid.addWidget(self._field(label, spin), index // 2, index % 2)

        rot = QDoubleSpinBox()
        rot.setRange(-360, 360)
        rot.setDecimals(1)
        rot.setSingleStep(0.5)
        rot.setSuffix("°")
        rot.setKeyboardTracking(False)
        rot.valueChanged.connect(lambda v: self._geometry_edited("rot", v))
        self._geo["rot"] = rot
        grid.addWidget(self._field("Rotation", rot), 2, 0, 1, 2)

        lay.addLayout(grid)
        self.refresh_geometry()
        return card

    def _property_card(self, item: LabelItem, title: str, keys: List[str]) -> Optional[QWidget]:
        rows = [(key, *SCHEMA_MAP[item.kind][key]) for key in keys if key in SCHEMA_MAP[item.kind]]
        if not rows:
            return None
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 13, 14, 14)
        lay.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("sectionLabel")
        lay.addWidget(heading)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for key, label, kind, opt in rows:
            widget = self._make_widget(item, key, label, kind, opt)
            if kind == "bool":
                form.addRow("", widget)
            else:
                form.addRow(self._small_label(label), widget)
        lay.addLayout(form)
        return card

    @staticmethod
    def _field(label: str, widget: QWidget) -> QWidget:
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lab = QLabel(label)
        lab.setObjectName("fieldLabel")
        lay.addWidget(lab)
        lay.addWidget(widget)
        return host

    @staticmethod
    def _small_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("fieldLabel")
        return label

    def _make_widget(self, item: LabelItem, key: str, label: str, kind: str, opt) -> QWidget:
        val = item.raw.get(key)
        if kind == "multiline":
            w = QPlainTextEdit(str(val))
            w.setFixedHeight(82)
            w.textChanged.connect(lambda: self._set(key, w.toPlainText()))
        elif kind == "line":
            w = QLineEdit(str(val))
            w.textEdited.connect(lambda t: self._set(key, t))
        elif kind == "font":
            w = QFontComboBox()
            w.setCurrentFont(QFont(str(val)))
            w.currentFontChanged.connect(lambda f: self._set(key, f.family()))
        elif kind == "float":
            w = QDoubleSpinBox()
            w.setRange(opt[0], opt[1])
            w.setDecimals(1)
            w.setSingleStep(1.0)
            w.setValue(float(val))
            if key == "size":
                w.setSuffix(" pt")
            elif key == "stroke_mm":
                w.setSuffix(" mm")
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v: self._set(key, float(v)))
        elif kind == "bool":
            w = QCheckBox(label)
            w.setChecked(bool(val))
            w.toggled.connect(lambda v: self._set(key, bool(v)))
        else:  # choice
            w = QComboBox()
            labels = CHOICE_LABELS.get(key, {})
            for option in opt:
                w.addItem(labels.get(option, str(option).title()), option)
            index = w.findData(str(val))
            if index >= 0:
                w.setCurrentIndex(index)
            w.currentIndexChanged.connect(lambda _i: self._set(key, w.currentData()))
        return w

    def _set(self, key, value) -> None:
        if self.item is None:
            return
        self.item.set_prop(key, value)
        self._on_edit()

    def _geometry_edited(self, key: str, v: float) -> None:
        it = self.item
        if it is None:
            return
        d = mm_to_dots(v)
        if key == "x":
            it.setPos(d, it.pos().y())
        elif key == "y":
            it.setPos(it.pos().x(), d)
        elif key == "w":
            it.set_size(d, it.h)
        elif key == "h":
            it.set_size(it.w, d)
        else:
            it.setRotation(v)
        it.update()
        self._on_edit()

    def refresh_geometry(self) -> None:
        it = self.item
        if it is None or not self._geo:
            return
        vals = {"x": dots_to_mm(it.pos().x()), "y": dots_to_mm(it.pos().y()), "w": dots_to_mm(it.w),
                "h": dots_to_mm(it.h), "rot": it.rotation()}
        for k, sp in self._geo.items():
            if abs(sp.value() - vals[k]) > 0.05:
                sp.blockSignals(True)
                sp.setValue(round(vals[k], 1))
                sp.blockSignals(False)


class LabelView(QGraphicsView):
    zoomChanged = Signal(float)

    def __init__(self, scene: LabelScene):
        super().__init__(scene)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                            | QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QGraphicsView { border: none; }")

    def fit(self) -> None:
        self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._emit_zoom()

    def zoom(self, factor: float) -> None:
        self.scale(factor, factor)
        self._emit_zoom()

    def _emit_zoom(self) -> None:
        self.zoomChanged.emit(self.transform().m11() * 100.0)

    def wheelEvent(self, e) -> None:
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        else:
            super().wheelEvent(e)


# --------------------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self, settings: Optional[Settings] = None, path: Optional[str] = None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.path: Optional[str] = None
        self.dirty = False
        self.media_key = "62x100"
        self.orientation = "landscape"
        self._undo: List[str] = []
        self._redo: List[str] = []
        self._loading = False
        self._worker: Optional[FuncWorker] = None

        self.setWindowTitle("qllabel")
        icon_path = Path(__file__).resolve().parent.parent / "data" / "qllabel.svg"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1360, 860)
        self.setMinimumSize(1120, 720)

        self.scene = LabelScene(Document().canvas_size(), editor=True)
        self.view = LabelView(self.scene)
        self.panel = PropertiesPanel(self._property_edited)
        self.panel.setObjectName("propertiesPanel")
        self.insert_panel = InsertPanel(self.add_item, self._select_layer)

        panel_scroll = QScrollArea()
        panel_scroll.setObjectName("propertiesScroll")
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setFrameShape(QFrame.Shape.NoFrame)
        panel_scroll.setWidget(self.panel)
        panel_scroll.setMinimumWidth(300)
        panel_scroll.setMaximumWidth(390)
        self.panel.setMinimumWidth(300)
        self.panel.setObjectName("propertiesInner")
        self.panel_scroll = panel_scroll

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(1)
        splitter.addWidget(self.insert_panel)
        splitter.addWidget(self.view)
        splitter.addWidget(panel_scroll)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([224, 800, 328])
        self.setCentralWidget(splitter)

        self._commit_timer = QTimer(self, singleShot=True, interval=450)
        self._commit_timer.timeout.connect(self._commit)
        self.scene.selectionChanged.connect(self._selection_changed)
        self.scene.geometryChanged.connect(self.panel.refresh_geometry)
        self.scene.committed.connect(self._commit_timer.start)

        self._build_actions()
        self._build_toolbar()
        self._build_status_bar()
        self.view.zoomChanged.connect(self._update_zoom)

        self._update_page_label()
        if path:
            self.open_path(path)
        else:
            self._reset_history()
            self._refresh_layers()
            self._update_title()
        QTimer.singleShot(0, self.view.fit)

    # ---------------------------------------------------------------- UI
    def _act(self, text, slot, shortcut=None, tip=None, icon_name=None) -> QAction:
        a = QAction(text, self)
        a.triggered.connect(slot)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setStatusTip(tip)
        if icon_name:
            a.setIcon(icons.icon(icon_name, theme.COLORS["text_soft"], 18))
        return a

    def _build_actions(self) -> None:
        a = self._act
        new = a("New label", self.new_doc, QKeySequence.StandardKey.New, "Start with a blank label", "plus")
        opn = a("Open…", self.open_dialog, QKeySequence.StandardKey.Open, "Open a .qllabel document", "folder")
        save = a("Save", self.save, QKeySequence.StandardKey.Save, "Save the current label", "save")
        saveas = a("Save as…", self.save_as, QKeySequence.StandardKey.SaveAs, "Save under a new name", "save")
        self.undo_a = a("Undo", self.undo, QKeySequence.StandardKey.Undo, "Undo the last change", "undo")
        self.redo_a = a("Redo", self.redo, QKeySequence.StandardKey.Redo, "Redo the last change", "redo")
        delete = a("Delete", self.delete_selected, QKeySequence.StandardKey.Delete, "Delete the selected object", "trash")
        dup = a("Duplicate", self.duplicate, "Ctrl+D", "Duplicate the selected object", "copy")
        selall = a("Select all", lambda: [i.setSelected(True) for i in self.scene.label_items()],
                   QKeySequence.StandardKey.SelectAll, "Select every object", "check-circle")
        front = a("Bring to front", lambda: self._z(+1), "Ctrl+]", "Move the selection above everything", "arrow-up")
        back = a("Send to back", lambda: self._z(-1), "Ctrl+[", "Move the selection below everything", "arrow-down")
        ch = a("Center horizontally", lambda: self._center(True), None, "Center on the label", "align-h")
        cv = a("Center vertically", lambda: self._center(False), None, "Center on the label", "align-v")
        fit = a("Zoom to fit", self.view.fit, "Ctrl+0", "Fit the whole label in the window", "fit")
        zin = a("Zoom in", lambda: self.view.zoom(1.2), "Ctrl++", "Zoom in", "zoom-in")
        zout = a("Zoom out", lambda: self.view.zoom(1 / 1.2), "Ctrl+-", "Zoom out", "zoom-out")
        t_text = a("Text", lambda: self.add_item("text"), None, "Add a text object", "text")
        t_qr = a("QR code", lambda: self.add_item("qr"), None, "Add a QR code", "qr")
        t_bar = a("Barcode", lambda: self.add_item("barcode"), None, "Add a barcode", "barcode")
        t_shape = a("Shape", lambda: self.add_item("shape"), None, "Add a line, box or ellipse", "shape")
        t_img = a("Image…", self.add_image, None, "Place a logo or artwork", "image")
        self.printa = a("Print label…", self.print_dialog, "Ctrl+P", "Print the current design", "printer")
        self.shipa = a("Print 4 x 6 shipping label…", self.print_shipping, None,
                       "Split a carrier label over two 62 x 100 mm labels", "split")
        status = a("Check printer", self.check_printer, None, "Read the loaded roll and printer errors", "printer")
        cal = a("Print calibration label", self.print_calibration, None,
                "Print a test label to check orientation", "check-circle")
        sett = a("Settings…", self.open_settings, None, "Printer and output settings", "settings")
        about = a("About qllabel", self.about, None, "About this application", "info")

        mb = self.menuBar()
        m = mb.addMenu("&File")
        for x in (new, opn, save, saveas):
            m.addAction(x)
        m.addSeparator()
        m.addAction(a("Quit", self.close, QKeySequence.StandardKey.Quit, None, "x"))
        m = mb.addMenu("&Edit")
        for x in (self.undo_a, self.redo_a, None, dup, delete, selall, None, front, back, None, ch, cv):
            m.addSeparator() if x is None else m.addAction(x)
        m = mb.addMenu("&Insert")
        for x in (t_text, t_qr, t_bar, t_shape, t_img):
            m.addAction(x)
        m = mb.addMenu("&View")
        for x in (zin, zout, fit):
            m.addAction(x)
        m = mb.addMenu("&Printer")
        for x in (self.printa, self.shipa, status, cal, None, sett):
            m.addSeparator() if x is None else m.addAction(x)
        mb.addMenu("&Help").addAction(about)

        self._file_actions = (new, opn, save, saveas)
        self._object_actions = (t_text, t_qr, t_bar, t_shape, t_img)
        self._edit_actions = (dup, delete)
        self._undo_actions = (self.undo_a, self.redo_a)
        self._zoom_actions = (zin, zout, fit)
        self._printer_actions = (self.printa, self.shipa, status, cal, sett)

    def _tool_button(self, action: QAction, text: bool = True, role: Optional[str] = None) -> QToolButton:
        button = QToolButton()
        button.setDefaultAction(action)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if text
                                  else Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setIconSize(QSize(18, 18))
        if role:
            button.setProperty("role", role)
        return button

    @staticmethod
    def _separator() -> QFrame:
        line = QFrame()
        line.setObjectName("toolbarSep")
        line.setFixedWidth(1)
        line.setFixedHeight(26)
        return line

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main")
        tb.setObjectName("mainToolbar")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(tb)

        brand = QWidget()
        brand_lay = QHBoxLayout(brand)
        brand_lay.setContentsMargins(2, 0, 10, 0)
        brand_lay.setSpacing(9)
        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(30).scaled(30, 30, Qt.AspectRatioMode.KeepAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
        brand_lay.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        name = QLabel("qllabel")
        name.setObjectName("brandName")
        tag = QLabel("Native label studio")
        tag.setObjectName("brandTag")
        brand_text.addWidget(name)
        brand_text.addWidget(tag)
        brand_lay.addLayout(brand_text)
        tb.addWidget(brand)
        tb.addWidget(self._separator())

        for action in self._file_actions[:2]:
            tb.addWidget(self._tool_button(action))
        tb.addWidget(self._tool_button(self._file_actions[2], text=False))
        tb.addWidget(self._separator())
        tb.addWidget(self._tool_button(self.undo_a, text=False))
        tb.addWidget(self._tool_button(self.redo_a, text=False))
        tb.addWidget(self._separator())
        tb.addWidget(self._tool_button(self._edit_actions[0], text=False))
        tb.addWidget(self._tool_button(self._edit_actions[1], text=False))
        tb.addWidget(self._separator())

        # Label media + orientation, arranged as two compact toolbar fields.
        media_field = QWidget()
        media_lay = QVBoxLayout(media_field)
        media_lay.setContentsMargins(0, 0, 0, 0)
        media_lay.setSpacing(1)
        media_label = QLabel("LABEL")
        media_label.setObjectName("brandTag")
        media_label.setStyleSheet("font-size:9px; font-weight:700; color:#7b8798;")
        media_lay.addWidget(media_label)
        self.media_combo = QComboBox()
        self.media_combo.setMinimumWidth(204)
        self.media_combo.setIconSize(QSize(15, 15))
        for k, mm in MEDIA.items():
            self.media_combo.addItem(icons.icon("tag", theme.COLORS["text_soft"], 15), mm.name, k)
        self.media_combo.currentIndexChanged.connect(self._doc_settings_changed)
        media_lay.addWidget(self.media_combo)
        tb.addWidget(media_field)

        orient_field = QWidget()
        orient_lay = QVBoxLayout(orient_field)
        orient_lay.setContentsMargins(0, 0, 0, 0)
        orient_lay.setSpacing(1)
        orient_label = QLabel("LAYOUT")
        orient_label.setObjectName("brandTag")
        orient_label.setStyleSheet("font-size:9px; font-weight:700; color:#7b8798;")
        orient_lay.addWidget(orient_label)
        self.orient_combo = QComboBox()
        self.orient_combo.setMinimumWidth(132)
        self.orient_combo.setIconSize(QSize(15, 15))
        self.orient_combo.addItem(icons.icon("rotate", theme.COLORS["text_soft"], 15), "Landscape", "landscape")
        self.orient_combo.addItem(icons.icon("rotate", theme.COLORS["text_soft"], 15), "Portrait", "portrait")
        self.orient_combo.currentIndexChanged.connect(self._doc_settings_changed)
        orient_lay.addWidget(self.orient_combo)
        tb.addWidget(orient_field)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)

        print_button = QToolButton()
        print_button.setDefaultAction(self.printa)
        print_button.setIcon(icons.icon("printer", "#ffffff", 18))
        print_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        print_button.setIconSize(QSize(18, 18))
        print_button.setCursor(Qt.CursorShape.PointingHandCursor)
        print_button.setProperty("role", "primary")
        tb.addWidget(print_button)

        self.print_menu_button = QToolButton()
        self.print_menu_button.setIcon(icons.icon("chevron-down", "#ffffff", 14))
        self.print_menu_button.setIconSize(QSize(14, 14))
        self.print_menu_button.setProperty("role", "primaryMenu")
        self.print_menu_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_menu_button.setFixedSize(30, 36)
        self.print_menu_button.setToolTip("More print options")
        self.print_menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        print_menu = QMenu(self.print_menu_button)
        print_menu.addAction(self.printa)
        print_menu.addAction(self.shipa)
        print_menu.addSeparator()
        print_menu.addAction(self._printer_actions[3])
        self.print_menu_button.setMenu(print_menu)
        tb.addWidget(self.print_menu_button)

        self._print_button = print_button

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        bar.setSizeGripEnabled(False)

        self.status_hint = QLabel("Ready")
        self.status_hint.setObjectName("muted")
        bar.addWidget(self.status_hint, 1)

        self.page_label = QLabel("")
        self.page_label.setObjectName("muted")
        bar.addPermanentWidget(self.page_label)
        bar.addPermanentWidget(self._separator())

        zoom_host = QWidget()
        zoom_lay = QHBoxLayout(zoom_host)
        zoom_lay.setContentsMargins(4, 0, 4, 0)
        zoom_lay.setSpacing(2)
        out = QToolButton()
        out.setIcon(icons.icon("zoom-out", theme.COLORS["text_soft"], 15))
        out.setIconSize(QSize(15, 15))
        out.setProperty("role", "compact")
        out.setFixedSize(24, 24)
        out.setToolTip("Zoom out")
        out.clicked.connect(lambda: self.view.zoom(1 / 1.2))
        self.zoom_label = QLabel("100%")
        self.zoom_label.setObjectName("muted")
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setFixedWidth(42)
        inn = QToolButton()
        inn.setIcon(icons.icon("zoom-in", theme.COLORS["text_soft"], 15))
        inn.setIconSize(QSize(15, 15))
        inn.setProperty("role", "compact")
        inn.setFixedSize(24, 24)
        inn.setToolTip("Zoom in")
        inn.clicked.connect(lambda: self.view.zoom(1.2))
        fit = QToolButton()
        fit.setIcon(icons.icon("fit", theme.COLORS["text_soft"], 15))
        fit.setIconSize(QSize(15, 15))
        fit.setProperty("role", "compact")
        fit.setFixedSize(24, 24)
        fit.setToolTip("Zoom to fit")
        fit.clicked.connect(self.view.fit)
        for widget in (out, self.zoom_label, inn, fit):
            zoom_lay.addWidget(widget)
        bar.addPermanentWidget(zoom_host)
        bar.addPermanentWidget(self._separator())

        self.printer_pill = QFrame()
        self.printer_pill.setObjectName("printerPill")
        pill_lay = QHBoxLayout(self.printer_pill)
        pill_lay.setContentsMargins(8, 2, 9, 2)
        pill_lay.setSpacing(6)
        self.printer_dot = QLabel("●")
        self.printer_dot.setObjectName("statusDot")
        pill_lay.addWidget(self.printer_dot)
        self.printer_label = QLabel("Printer not checked")
        self.printer_label.setObjectName("printerText")
        pill_lay.addWidget(self.printer_label)
        bar.addPermanentWidget(self.printer_pill)
        self.set_printer_state("unknown", "Printer not checked")

    def _update_zoom(self, percent: float) -> None:
        self.zoom_label.setText(f"{round(percent)}%")

    def set_printer_state(self, state: str, text: str) -> None:
        self.printer_pill.setProperty("state", state)
        self.printer_label.setText(text)
        self.printer_pill.style().unpolish(self.printer_pill)
        self.printer_pill.style().polish(self.printer_pill)
        self.printer_dot.setText("●" if state != "error" else "●")

    def _update_page_label(self) -> None:
        media = MEDIA.get(self.media_key)
        if media is None:
            return
        self.page_label.setText(f"{media.tape_mm} x {media.length_mm} mm  ·  300 dpi")

    # ------------------------------------------------------ document <-> scene
    def current_doc(self) -> Document:
        return Document(media=self.media_key, orientation=self.orientation,
                        items=[i.to_dict() for i in self.scene.label_items()])

    def load_doc(self, doc: Document) -> None:
        self._loading = True
        self.scene.clearSelection()
        for i in list(self.scene.items()):
            self.scene.removeItem(i)
        self.media_key, self.orientation = doc.media, doc.orientation
        for combo, val in ((self.media_combo, doc.media), (self.orient_combo, doc.orientation)):
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(val))
            combo.blockSignals(False)
        w, h = doc.canvas_size()
        self.scene.set_page(w, h)
        for d in doc.items:
            self.scene.addItem(LabelItem.from_dict(d))
        self._loading = False
        self.panel.set_item(None)
        self._update_page_label()
        self._refresh_layers()
        QTimer.singleShot(0, self.view.fit)

    def _doc_settings_changed(self) -> None:
        if self._loading:
            return
        self.media_key = self.media_combo.currentData()
        self.orientation = self.orient_combo.currentData()
        w, h = self.current_doc().canvas_size()
        self.scene.set_page(w, h)
        self._update_page_label()
        self.view.fit()
        self._commit()

    # ------------------------------------------------------------ history
    def _snap(self) -> str:
        return json.dumps(self.current_doc().to_dict(), sort_keys=True)

    def _reset_history(self) -> None:
        self._undo = [self._snap()]
        self._redo = []
        self.dirty = False
        self._update_title()

    def _commit(self) -> None:
        self._commit_timer.stop()
        if self._loading:
            return
        s = self._snap()
        if s != self._undo[-1]:
            self._undo.append(s)
            self._redo.clear()
            self.dirty = True
            self._update_title()
            self._refresh_layers()

    def undo(self) -> None:
        self._commit()
        if len(self._undo) > 1:
            self._redo.append(self._undo.pop())
            self.load_doc(Document.from_dict(json.loads(self._undo[-1])))
            self.dirty = True
            self._update_title()

    def redo(self) -> None:
        if self._redo:
            s = self._redo.pop()
            self._undo.append(s)
            self.load_doc(Document.from_dict(json.loads(s)))
            self.dirty = True
            self._update_title()

    def _property_edited(self) -> None:
        self._commit_timer.start()

    def _selection_changed(self) -> None:
        try:
            sel = [i for i in self.scene.selectedItems() if isinstance(i, LabelItem)]
            item = sel[0] if len(sel) == 1 else None
            self.panel.set_item(item)
            self.insert_panel.sync_selection(item)
        except RuntimeError:     # window is being torn down
            pass

    def _select_layer(self, item: LabelItem) -> None:
        self.scene.clearSelection()
        item.setSelected(True)
        self.view.centerOn(item)

    def _refresh_layers(self) -> None:
        selected = next((i for i in self.scene.selectedItems() if isinstance(i, LabelItem)), None)
        self.insert_panel.refresh(self.scene.label_items(), selected)

    def _update_title(self) -> None:
        name = Path(self.path).name if self.path else "Untitled"
        marker = " •" if self.dirty else ""
        self.setWindowTitle(f"{name}{marker} — qllabel")

    # ------------------------------------------------------------ editing
    def add_item(self, kind: str, props: Optional[dict] = None) -> LabelItem:
        it = LabelItem(kind, props=props)
        w, h = self.scene.page.width(), self.scene.page.height()
        it.setPos(round((w - it.w) / 2), round((h - it.h) / 2))
        self.scene.clearSelection()
        self.scene.addItem(it)
        it.setSelected(True)
        self._commit()
        self.view.ensureVisible(it, 40, 40)
        return it

    def add_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Insert image", "",
                                              "Images (*.png *.jpg *.jpeg *.bmp *.gif *.svg *.webp)")
        if not path:
            return
        try:
            data = encode_image_file(path)
        except ValueError as e:
            QMessageBox.warning(self, "Image", str(e))
            return
        self.add_item("image", {"data": data})

    def delete_selected(self) -> None:
        for i in self.scene.selectedItems():
            self.scene.removeItem(i)
        self._commit()
        self._refresh_layers()

    def duplicate(self) -> None:
        new = []
        for i in self.scene.selectedItems():
            if isinstance(i, LabelItem):
                d = i.to_dict()
                d["x"] += 24
                d["y"] += 24
                new.append(LabelItem.from_dict(d))
        self.scene.clearSelection()
        for n in new:
            self.scene.addItem(n)
            n.setSelected(True)
        self._commit()
        self._refresh_layers()

    def _z(self, direction: int) -> None:
        items = self.scene.label_items()
        zs = [i.zValue() for i in items] or [0]
        for i in self.scene.selectedItems():
            i.setZValue((max(zs) + 1) if direction > 0 else (min(zs) - 1))
        self._commit()
        self._refresh_layers()

    def _center(self, horizontal: bool) -> None:
        page = self.scene.page.center()
        for i in self.scene.selectedItems():
            if isinstance(i, LabelItem):
                c = i.sceneBoundingRect().center()
                delta = QPointF(page.x() - c.x(), 0) if horizontal else QPointF(0, page.y() - c.y())
                i.setPos(i.pos() + delta)
        self.scene.geometryChanged.emit()
        self._commit()

    # --------------------------------------------------------------- files
    def _confirm_discard(self) -> bool:
        self._commit()
        if not self.dirty:
            return True
        r = QMessageBox.question(self, "Unsaved changes", "Discard unsaved changes?",
                                 QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        return r == QMessageBox.StandardButton.Discard

    def new_doc(self) -> None:
        if self._confirm_discard():
            self.path = None
            self.load_doc(Document())
            self._reset_history()

    def open_dialog(self) -> None:
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open label", "", FILE_FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> None:
        try:
            doc = Document.load(path)
            self.load_doc(doc)
        except Exception as e:
            QMessageBox.critical(self, "Open failed", str(e))
            return
        self.path = path
        self._reset_history()

    def save(self) -> bool:
        if not self.path:
            return self.save_as()
        try:
            self.current_doc().save(self.path)
        except OSError as e:
            QMessageBox.critical(self, "Save failed", str(e))
            return False
        self._commit()
        self.dirty = False
        self._update_title()
        self.status_hint.setText(f"Saved {Path(self.path).name}")
        return True

    def save_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(self, "Save label", self.path or "label.qllabel", FILE_FILTER)
        if not path:
            return False
        if not path.endswith(".qllabel"):
            path += ".qllabel"
        self.path = path
        return self.save()

    def closeEvent(self, e) -> None:
        if self._confirm_discard():
            e.accept()
        else:
            e.ignore()

    # ------------------------------------------------------------- printing
    def _run(self, func, on_done, title: str) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        dlg = QProgressDialog(title, None, 0, 100, self)
        dlg.setWindowTitle("qllabel")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setMinimumWidth(400)
        dlg.setAutoClose(False)
        dlg.setValue(0)
        w = FuncWorker(func, self)
        w.progress.connect(lambda f, m: (dlg.setLabelText(m), dlg.setValue(int(f * 100))))

        def finish(result):
            dlg.close()
            on_done(result)

        def fail(msg):
            dlg.close()
            QMessageBox.critical(self, "Printer", msg)
            self.set_printer_state("error", "Printer error")

        w.done.connect(finish)
        w.failed.connect(fail)
        self._worker = w
        w.start()

    def print_dialog(self) -> None:
        self._commit()
        doc = self.current_doc()
        if not doc.items:
            QMessageBox.information(self, "Print", "The label is empty.")
            return
        dlg = PrintDialog(self, doc, self.settings)
        if dlg.exec() != PrintDialog.DialogCode.Accepted:
            return
        self.settings.auto_cut = dlg.cut.isChecked()
        copies = dlg.copies.value()
        rows_data = dlg.rows if dlg.rows is not None else [{}]
        pages = []
        for idx, row in enumerate(rows_data, start=1):
            rows = render_rows(doc, self.settings, row, idx)
            pages.extend([rows] * copies)
        self._send(pages, doc.media_spec)

    def print_shipping(self) -> None:
        dlg = ShippingDialog(self, self.settings)
        if dlg.exec() != ShippingDialog.DialogCode.Accepted or not dlg.path:
            return
        from ..shipping import print_shipping_label
        s = self.settings
        path, overlap = dlg.path, dlg.overlap.value()
        safe, copies = dlg.safe.isChecked(), dlg.copies.value()
        self._run(lambda note: print_shipping_label(path, s, overlap_mm=overlap, copies=copies,
                                                    safe_split=safe, progress=note),
                  self._printed, "Splitting and printing…")

    def print_calibration(self) -> None:
        doc = calibration_doc()
        self._send([render_rows(doc, self.settings, {}, 1)], doc.media_spec)

    def _send(self, pages, media) -> None:
        s = self.settings
        self._run(lambda note: print_pages(pages, media, s, note),
                  self._printed, "Printing…")

    def _printed(self, res) -> None:
        if res.pages_confirmed >= res.pages_sent:
            self.status_hint.setText(f"Printed {res.pages_sent} label(s)")
        else:
            self.status_hint.setText(f"Sent {res.pages_sent} label(s); completion not confirmed")
        self.set_printer_state("ready", "QL-700 · ready")

    def check_printer(self) -> None:
        s = self.settings
        self._run(lambda note: query_status(s), self._show_status, "Contacting printer…")

    def _show_status(self, st) -> None:
        text = f"Loaded: {st.media_text}"
        if st.errors:
            text += " — " + ", ".join(st.errors)
        self.set_printer_state("error" if st.errors else "ready", "QL-700 · " +
                               ("error" if st.errors else "ready"))
        QMessageBox.information(self, "Printer status", text)

    def open_settings(self) -> None:
        dlg = SettingsDialog(self, self.settings)
        if dlg.exec():
            self.settings = dlg.apply()
            try:
                self.settings.save()
            except OSError as e:
                QMessageBox.warning(self, "Settings", f"Could not save settings: {e}")

    def about(self) -> None:
        AboutDialog(self, __version__).exec()
