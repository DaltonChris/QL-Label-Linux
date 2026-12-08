"""Graphics items for label objects (text, QR, barcode, shape, image).

One item class handles every kind so that the on-screen editor and the headless
renderer share *exactly* the same drawing code.
"""
from __future__ import annotations

import base64
import hashlib
from typing import Dict, Optional

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QImage, QPainter, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsScene

from .media import DOTS_PER_MM, DPI, dots_to_mm, mm_to_dots
from .model import substitute

SNAP_MM = 0.2                             # snap grid in millimetres
SNAP = DOTS_PER_MM * SNAP_MM
MIN_SIZE = 12
HANDLE = 30

SYMBOLOGIES = ["code128", "code39", "ean13", "ean8", "upca", "itf"]
QR_LEVELS = ["L", "M", "Q", "H"]

DEFAULTS = {
    "text": dict(w=520, h=170, p=dict(text="Text", font="Sans Serif", size=36.0, bold=False, italic=False,
                                      halign="center", valign="middle", fit=True, invert=False)),
    "qr": dict(w=260, h=260, p=dict(data="https://example.com", ec="M")),
    "barcode": dict(w=520, h=170, p=dict(data="1234567890", symbology="code128", show_text=True)),
    "shape": dict(w=300, h=120, p=dict(shape="rect", stroke_mm=0.5, fill=False)),
    "image": dict(w=300, h=300, p=dict(data="", dither=True, invert=False)),
}

# (key, label, widget, options) - drives the properties panel
SCHEMA = {
    "text": [("text", "Text", "multiline", None), ("font", "Font", "font", None),
             ("size", "Size (pt)", "float", (3.0, 400.0)), ("bold", "Bold", "bool", None),
             ("italic", "Italic", "bool", None), ("halign", "Align", "choice", ["left", "center", "right"]),
             ("valign", "Vertical", "choice", ["top", "middle", "bottom"]),
             ("fit", "Shrink to fit box", "bool", None), ("invert", "White on black", "bool", None)],
    "qr": [("data", "Content", "multiline", None), ("ec", "Error correction", "choice", QR_LEVELS)],
    "barcode": [("data", "Content", "line", None), ("symbology", "Type", "choice", SYMBOLOGIES),
                ("show_text", "Show text", "bool", None)],
    "shape": [("shape", "Shape", "choice", ["rect", "ellipse"]), ("stroke_mm", "Outline (mm)", "float", (0.0, 20.0)),
              ("fill", "Filled", "bool", None)],
    "image": [("dither", "Dither (photos)", "bool", None), ("invert", "Invert", "bool", None)],
}

_fit_cache: Dict[tuple, int] = {}
_qr_cache: Dict[tuple, list] = {}
_img_cache: Dict[tuple, QImage] = {}
_BLACK, _WHITE = QColor(0, 0, 0), QColor(255, 255, 255)


def _font(p: dict, px: int) -> QFont:
    f = QFont(p.get("font") or "Sans Serif")
    f.setBold(bool(p.get("bold")))
    f.setItalic(bool(p.get("italic")))
    f.setPixelSize(max(2, px))
    return f


def _draw_text(painter: QPainter, rect: QRectF, p: dict) -> None:
    text = str(p.get("text", ""))
    invert = bool(p.get("invert"))
    if invert:
        painter.fillRect(rect, _BLACK)
    inner = rect.adjusted(6, 4, -6, -4) if invert else rect
    ha = {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
          "right": Qt.AlignmentFlag.AlignRight}.get(p.get("halign"), Qt.AlignmentFlag.AlignHCenter)
    va = {"top": Qt.AlignmentFlag.AlignTop, "middle": Qt.AlignmentFlag.AlignVCenter,
          "bottom": Qt.AlignmentFlag.AlignBottom}.get(p.get("valign"), Qt.AlignmentFlag.AlignVCenter)
    flags = ha.value | va.value | Qt.TextFlag.TextWordWrap.value
    px = max(4, round(float(p.get("size", 36)) * DPI / 72))
    if p.get("fit"):
        key = (text, round(inner.width()), round(inner.height()), p.get("font"), px,
               bool(p.get("bold")), bool(p.get("italic")))
        if key not in _fit_cache:
            size = px
            while size > 4:
                br = QFontMetricsF(_font(p, size)).boundingRect(inner, flags, text)
                if br.height() <= inner.height() + 0.5 and br.width() <= inner.width() + 0.5:
                    break
                size -= 1
            _fit_cache[key] = size
            if len(_fit_cache) > 2000:
                _fit_cache.clear()
        px = _fit_cache[key]
    painter.setFont(_font(p, px))
    painter.setPen(_WHITE if invert else _BLACK)
    painter.drawText(inner, flags, text)


def _draw_placeholder(painter: QPainter, rect: QRectF, msg: str) -> None:
    painter.setPen(QPen(_BLACK, 2, Qt.PenStyle.DashLine))
    painter.drawRect(rect.adjusted(2, 2, -2, -2))
    painter.setFont(_font({}, max(10, min(40, int(rect.height() / 4)))))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value, msg)


def _draw_qr(painter: QPainter, rect: QRectF, p: dict) -> None:
    import qrcode
    from qrcode import constants
    data = str(p.get("data", ""))
    if not data:
        return _draw_placeholder(painter, rect, "QR")
    ec = p.get("ec", "M")
    key = (data, ec)
    if key not in _qr_cache:
        level = {"L": constants.ERROR_CORRECT_L, "M": constants.ERROR_CORRECT_M,
                 "Q": constants.ERROR_CORRECT_Q, "H": constants.ERROR_CORRECT_H}[ec]
        qr = qrcode.QRCode(error_correction=level, border=0, box_size=1)
        qr.add_data(data)
        qr.make(fit=True)
        _qr_cache[key] = qr.get_matrix()
    m = _qr_cache[key]
    n = len(m)
    mod = int(min(rect.width(), rect.height()) // (n + 4))     # 2-module quiet zone each side
    if mod < 1:
        return _draw_placeholder(painter, rect, "QR too small")
    ox = int((rect.width() - mod * n) / 2)
    oy = int((rect.height() - mod * n) / 2)
    for y, row in enumerate(m):
        x = 0
        while x < n:
            if row[x]:
                x2 = x
                while x2 < n and row[x2]:
                    x2 += 1
                painter.fillRect(QRectF(ox + x * mod, oy + y * mod, (x2 - x) * mod, mod), _BLACK)
                x = x2
            else:
                x += 1


def _barcode_bits(symbology: str, data: str) -> str:
    from barcode import get_barcode_class
    cls = get_barcode_class(symbology)
    code = cls(data, add_checksum=False) if symbology == "code39" else cls(data)
    return code.build()[0]


def _draw_barcode(painter: QPainter, rect: QRectF, p: dict) -> None:
    data = str(p.get("data", ""))
    if not data:
        return _draw_placeholder(painter, rect, "Barcode")
    try:
        bits = _barcode_bits(p.get("symbology", "code128"), data)
    except Exception as e:  # invalid data for this symbology
        return _draw_placeholder(painter, rect, f"Invalid {p.get('symbology')}: {str(e)[:60]}")
    n = len(bits)
    show = bool(p.get("show_text", True))
    text_h = int(max(26, rect.height() * 0.2)) if show else 0
    bar_h = int(rect.height() - text_h - (4 if show else 0))
    mod = int(rect.width() // n)
    if mod < 1 or bar_h < 4:
        return _draw_placeholder(painter, rect, "Barcode too small")
    ox = int((rect.width() - mod * n) / 2)
    x = 0
    while x < n:
        if bits[x] == "1":
            x2 = x
            while x2 < n and bits[x2] == "1":
                x2 += 1
            painter.fillRect(QRectF(ox + x * mod, 0, (x2 - x) * mod, bar_h), _BLACK)
            x = x2
        else:
            x += 1
    if show:
        f = QFont("DejaVu Sans Mono")
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPixelSize(int(text_h * 0.8))
        painter.setFont(f)
        painter.setPen(_BLACK)
        painter.drawText(QRectF(0, bar_h + 4, rect.width(), text_h), Qt.AlignmentFlag.AlignCenter.value, data)


def _draw_shape(painter: QPainter, rect: QRectF, p: dict) -> None:
    stroke = mm_to_dots(float(p.get("stroke_mm", 0.5)))
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    if p.get("fill"):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(_BLACK)
        r = rect
    elif stroke > 0:
        pen = QPen(_BLACK, stroke)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        r = rect.adjusted(stroke / 2, stroke / 2, -stroke / 2, -stroke / 2)
    else:
        return
    if p.get("shape") == "ellipse":
        painter.drawEllipse(r)
    else:
        painter.drawRect(r)


def _prepared_image(p: dict, tw: int, th: int) -> Optional[QImage]:
    b64 = p.get("data", "")
    if not b64:
        return None
    key = (hashlib.md5(b64.encode()).hexdigest(), tw, th, bool(p.get("dither")), bool(p.get("invert")))
    if key in _img_cache:
        return _img_cache[key]
    src = QImage.fromData(QByteArray(base64.b64decode(b64)))
    if src.isNull():
        return None
    flat = QImage(src.size(), QImage.Format.Format_ARGB32)
    flat.fill(_WHITE)
    qp = QPainter(flat)
    qp.drawImage(0, 0, src)
    qp.end()
    img = flat.scaled(tw, th, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if p.get("invert"):
        img.invertPixels()
    if p.get("dither"):
        img = (img.convertToFormat(QImage.Format.Format_Grayscale8)
               .convertToFormat(QImage.Format.Format_Mono, Qt.ImageConversionFlag.DiffuseDither)
               .convertToFormat(QImage.Format.Format_ARGB32))
    if len(_img_cache) > 40:
        _img_cache.clear()
    _img_cache[key] = img
    return img


def _draw_image(painter: QPainter, rect: QRectF, p: dict) -> None:
    img = _prepared_image(p, max(1, int(rect.width())), max(1, int(rect.height())))
    if img is None:
        return _draw_placeholder(painter, rect, "Image")
    painter.drawImage(QPointF((rect.width() - img.width()) / 2, (rect.height() - img.height()) / 2), img)


_DRAW = {"text": _draw_text, "qr": _draw_qr, "barcode": _draw_barcode, "shape": _draw_shape, "image": _draw_image}


def encode_image_file(path: str, max_px: int = 1400) -> str:
    """Load an image file, downscale if huge, return base64 PNG."""
    img = QImage(path)
    if img.isNull():
        raise ValueError(f"Cannot read image: {path}")
    if max(img.width(), img.height()) > max_px:
        img = img.scaled(max_px, max_px, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return base64.b64encode(bytes(ba)).decode("ascii")


class LabelScene(QGraphicsScene):
    geometryChanged = Signal()   # an item moved/resized
    committed = Signal()         # an interactive edit finished (undo point)

    def __init__(self, size=(1109, 696), parent=None, editor: bool = False):
        super().__init__(parent)
        self.page = QRectF(0, 0, *size)
        self.editor = editor
        self._update_rect()

    def set_page(self, w: int, h: int) -> None:
        self.page = QRectF(0, 0, w, h)
        self._update_rect()

    def _update_rect(self) -> None:
        self.setSceneRect(self.page.adjusted(-100, -100, 100, 100))
        self.update()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor("#eef2f8"))

        if self.editor:
            # A quiet dotted work surface, then a stack of soft shadows under
            # the die-cut label to lift it off the background.
            painter.setPen(QPen(QColor("#d7dfea"), 1.4))
            grid = 60.0
            x = rect.left() - rect.left() % grid
            while x < rect.right():
                y = rect.top() - rect.top() % grid
                while y < rect.bottom():
                    painter.drawPoint(QPointF(x, y))
                    y += grid
                x += grid

            painter.fillRect(self.page.translated(10, 12), QColor(15, 23, 42, 16))
            painter.fillRect(self.page.translated(5, 6), QColor(15, 23, 42, 22))

        painter.fillRect(self.page, _WHITE)
        painter.setPen(QPen(QColor("#c7d2e0"), 0))
        painter.drawRect(self.page)

        if not self.editor:
            return

        # Millimetre ruler ticks along the top and left of the label.
        mm = DOTS_PER_MM
        painter.setPen(QPen(QColor("#bcc8d8"), 0))
        step = int(10 * mm)
        major = int(50 * mm)
        x = 0
        while x <= int(self.page.width()):
            length = 11 if x % major == 0 else 6
            painter.drawLine(QPointF(self.page.left() + x, self.page.top() - 3),
                             QPointF(self.page.left() + x, self.page.top() - 3 - length))
            x += step
        y = 0
        while y <= int(self.page.height()):
            length = 11 if y % major == 0 else 6
            painter.drawLine(QPointF(self.page.left() - 3, self.page.top() + y),
                             QPointF(self.page.left() - 3 - length, self.page.top() + y))
            y += step
        font = QFont("Inter")
        font.setPixelSize(13)
        painter.setFont(font)
        painter.setPen(QColor("#94a3b8"))
        x = 0
        while x <= int(self.page.width()):
            if x and x % major == 0:
                painter.drawText(QPointF(self.page.left() + x + 3, self.page.top() - 18),
                                 f"{round(x / mm)}")
            x += step

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        if not self.editor or any(isinstance(i, LabelItem) for i in self.items()):
            return
        card = QRectF(self.page.center().x() - 275, self.page.center().y() - 76, 550, 152)
        painter.setPen(QPen(QColor("#c3cfdf"), 2, Qt.PenStyle.DashLine))
        painter.setBrush(QColor(248, 250, 252, 235))
        painter.drawRoundedRect(card, 18, 18)
        title = QFont("Inter")
        title.setPixelSize(24)
        title.setBold(True)
        painter.setFont(title)
        painter.setPen(QColor("#475569"))
        painter.drawText(card.adjusted(20, 34, -20, -74), Qt.AlignmentFlag.AlignCenter, "Your label is empty")
        body = QFont("Inter")
        body.setPixelSize(16)
        painter.setFont(body)
        painter.setPen(QColor("#94a3b8"))
        painter.drawText(card.adjusted(20, 84, -20, -20),
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                         "Add text, a QR code, a barcode or an image from the panel on the left.")

    def label_items(self):
        return [i for i in self.items(Qt.SortOrder.AscendingOrder) if isinstance(i, LabelItem)]


class LabelItem(QGraphicsItem):
    def __init__(self, kind: str, w: Optional[float] = None, h: Optional[float] = None,
                 props: Optional[dict] = None, raw: Optional[dict] = None):
        super().__init__()
        d = DEFAULTS[kind]
        self.kind = kind
        self.w = float(w if w is not None else d["w"])
        self.h = float(h if h is not None else d["h"])
        self.p = dict(d["p"])
        if props:
            self.p.update(props)
        self.raw = raw if raw is not None else dict(self.p)   # un-substituted values (for saving)
        self._resizing = False
        self._internal = False
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setTransformOriginPoint(self.w / 2, self.h / 2)

    # ---- serialisation -------------------------------------------------
    def to_dict(self) -> dict:
        return {"type": self.kind, "x": round(self.pos().x(), 1), "y": round(self.pos().y(), 1),
                "w": round(self.w, 1), "h": round(self.h, 1), "rotation": round(self.rotation(), 2),
                "props": dict(self.raw)}

    @classmethod
    def from_dict(cls, d: dict, row=None, index: int = 1) -> "LabelItem":
        kind = d["type"]
        if kind not in DEFAULTS:
            raise ValueError(f"Unknown item type '{kind}'")
        raw = dict(DEFAULTS[kind]["p"])
        raw.update(d.get("props", {}))
        shown = dict(raw)
        for key in ("text", "data"):
            if key in shown and kind != "image":
                shown[key] = substitute(str(shown[key]), row, index)
        it = cls(kind, d.get("w"), d.get("h"), shown, raw=raw)
        it.setPos(float(d.get("x", 0)), float(d.get("y", 0)))
        it.setRotation(float(d.get("rotation", 0)))
        return it

    # ---- properties ----------------------------------------------------
    def set_prop(self, key: str, value) -> None:
        self.p[key] = value
        self.raw[key] = value
        self.update()

    def set_size(self, w: float, h: float) -> None:
        """Resize keeping the top-left corner fixed on the page, even when rotated."""
        w, h = max(MIN_SIZE, float(w)), max(MIN_SIZE, float(h))
        before = self.mapToScene(QPointF(0, 0))
        self.prepareGeometryChange()
        self.w, self.h = w, h
        self.setTransformOriginPoint(w / 2, h / 2)
        after = self.mapToScene(QPointF(0, 0))
        self._internal = True
        self.setPos(self.pos() + before - after)
        self._internal = False
        self._notify()

    def _notify(self) -> None:
        sc = self.scene()
        if isinstance(sc, LabelScene):
            sc.geometryChanged.emit()

    # ---- painting ------------------------------------------------------
    def boundingRect(self) -> QRectF:
        return QRectF(-4, -42, self.w + 48, self.h + 50)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        rect = QRectF(0, 0, self.w, self.h)
        painter.save()
        painter.setClipRect(rect)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        _DRAW[self.kind](painter, rect, self.p)
        painter.restore()
        if self.isSelected():
            painter.setPen(QPen(QColor("#2563eb"), 0, Qt.PenStyle.SolidLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)

            # Readable dimensions above the object while it is selected.
            text = f"{dots_to_mm(self.w):.1f} x {dots_to_mm(self.h):.1f} mm"
            font = QFont("Inter")
            font.setPixelSize(15)
            font.setBold(True)
            painter.setFont(font)
            width = QFontMetricsF(font).horizontalAdvance(text) + 18
            chip = QRectF(self.w / 2 - width / 2, -30, width, 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(37, 99, 235, 242))
            painter.drawRoundedRect(chip, 7, 7)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, text)

            # The single functional resize handle, styled as a round grip.
            painter.setPen(QPen(QColor("#2563eb"), 4))
            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(QPointF(self.w, self.h), 13, 13)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#2563eb"))
            painter.drawEllipse(QPointF(self.w, self.h), 5, 5)

    # ---- interaction ---------------------------------------------------
    def _in_handle(self, pos: QPointF) -> bool:
        return (self.isSelected() and abs(pos.x() - self.w) <= HANDLE and abs(pos.y() - self.h) <= HANDLE)

    def hoverMoveEvent(self, e) -> None:
        self.setCursor(QCursor(Qt.CursorShape.SizeFDiagCursor if self._in_handle(e.pos())
                               else Qt.CursorShape.ArrowCursor))
        super().hoverMoveEvent(e)

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.LeftButton and self._in_handle(e.pos()):
            self._resizing = True
            self._rs = (e.pos(), self.w, self.h)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e) -> None:
        if self._resizing:
            p0, w0, h0 = self._rs
            d = e.pos() - p0
            snap = lambda v: max(MIN_SIZE, round(v / SNAP) * SNAP)
            self.set_size(snap(w0 + d.x()), snap(h0 + d.y()))
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        was = self._resizing
        self._resizing = False
        super().mouseReleaseEvent(e)
        sc = self.scene()
        if isinstance(sc, LabelScene):
            sc.committed.emit()

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and not self._internal:
            return QPointF(round(value.x() / SNAP) * SNAP, round(value.y() / SNAP) * SNAP)
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged and not self._internal:
            self._notify()
        return super().itemChange(change, value)
