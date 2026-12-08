"""Document -> 1-bit raster rows ready for the printer."""
from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter

from .items import LabelItem, LabelScene
from .media import HEAD_PINS, Media
from .model import Document
from .settings import Settings


def build_scene(doc: Document, row: Optional[Dict[str, str]] = None, index: int = 1) -> LabelScene:
    w, h = doc.canvas_size()
    scene = LabelScene((w, h))
    for d in doc.items:
        scene.addItem(LabelItem.from_dict(d, row, index))
    return scene


def render_document(doc: Document, row: Optional[Dict[str, str]] = None, index: int = 1,
                    *, scale_x: float = 1.0, scale_y: float = 1.0) -> QImage:
    """Render the design on a white canvas at 300 dpi (no editor chrome).

    ``scale_x``/``scale_y`` allow oversampling in high-resolution print mode.
    """
    scene = build_scene(doc, row, index)
    w, h = doc.canvas_size()
    out_w, out_h = max(1, round(w * scale_x)), max(1, round(h * scale_y))
    img = QImage(out_w, out_h, QImage.Format.Format_ARGB32)
    img.fill(QColor(255, 255, 255))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    scene.render(p, QRectF(0, 0, out_w, out_h), QRectF(0, 0, w, h))
    p.end()
    # keep Python reference semantic simple: scene is garbage-collected after render
    return img


def qimage_to_gray(img: QImage) -> np.ndarray:
    g = img.convertToFormat(QImage.Format.Format_Grayscale8)
    w, h = g.width(), g.height()
    buf = np.frombuffer(bytes(g.constBits()), dtype=np.uint8, count=g.sizeInBytes())
    return buf.reshape(h, g.bytesPerLine())[:, :w].copy()


def feed_scale(settings: Settings) -> int:
    """Raster rows per 300 dpi row: 2 in the QL-700's 600 dpi feed mode."""
    return 2 if settings.high_resolution else 1


def image_to_print_bits(img: QImage, media: Media, settings: Settings,
                        orientation: str = "landscape") -> np.ndarray:
    """Black=True bitmap for any QImage already sized to the label canvas.

    ``orientation`` must match the canvas used to make ``img``: landscape canvases
    are rotated clockwise because the head prints across the 62 mm tape.
    """
    bits = qimage_to_gray(img) < settings.threshold
    if settings.mirror_design:
        bits = bits[:, ::-1]                 # flip the design left-right (QL-700 prints it mirrored otherwise)
    if orientation == "landscape":
        bits = np.rot90(bits, k=-1)          # clockwise: design top -> printed right side
    if settings.rotate_180:
        bits = bits[::-1, ::-1]
    expected = (media.printable_h * feed_scale(settings), media.printable_w)
    if bits.shape != expected:
        raise ValueError(f"unexpected raster size {bits.shape}, expected {expected}")
    return np.ascontiguousarray(bits)


def image_to_rows(img: QImage, media: Media, settings: Settings,
                  orientation: str = "landscape") -> List[bytes]:
    """Encode a pre-sized canvas image as printer raster rows."""
    return bits_to_rows(image_to_print_bits(img, media, settings, orientation), media)


def to_print_bits(img: QImage, doc: Document, settings: Settings) -> np.ndarray:
    """Black=True bitmap oriented exactly as sent to the printer: (printable_h, printable_w)."""
    return image_to_print_bits(img, doc.media_spec, settings, doc.orientation)


def bits_to_rows(bits: np.ndarray, media: Media) -> List[bytes]:
    h, w = bits.shape
    padded = np.zeros((h, HEAD_PINS), dtype=bool)
    padded[:, media.left_offset:media.left_offset + w] = bits
    return [r.tobytes() for r in np.packbits(padded, axis=1)]


def render_rows(doc: Document, settings: Settings, row: Optional[Dict[str, str]] = None, index: int = 1) -> List[bytes]:
    scale = feed_scale(settings)
    sx, sy = (scale, 1) if doc.orientation == "landscape" else (1, scale)
    img = render_document(doc, row, index, scale_x=sx, scale_y=sy)
    bits = to_print_bits(img, doc, settings)
    return bits_to_rows(bits, doc.media_spec)


def bits_to_qimage(bits: np.ndarray) -> QImage:
    h, w = bits.shape
    data = np.where(bits, 0, 255).astype(np.uint8)
    img = QImage(data.tobytes(), w, h, w, QImage.Format.Format_Grayscale8)
    return img.copy()


def calibration_doc() -> Document:
    """Calibration label: shows orientation, extents, text, QR and barcode."""
    def t(x, y, w, h, text, size, **kw):
        props = dict(text=text, size=size, fit=True)
        props.update(kw)
        return {"type": "text", "x": x, "y": y, "w": w, "h": h, "rotation": 0, "props": props}
    return Document(media="62x100", orientation="landscape", items=[
        {"type": "shape", "x": 4, "y": 4, "w": 1101, "h": 688, "rotation": 0,
         "props": {"shape": "rect", "stroke_mm": 1.0, "fill": False}},
        t(24, 24, 480, 80, "TOP-LEFT", 28, halign="left", valign="top", bold=True),
        t(605, 592, 480, 80, "BOTTOM-RIGHT", 28, halign="right", valign="bottom", bold=True),
        t(24, 592, 400, 80, "bottom-left", 20, halign="left", valign="bottom"),
        t(700, 24, 385, 80, "top-right", 20, halign="right", valign="top"),
        t(380, 130, 350, 440, "F", 200, bold=True),
        t(700, 200, 385, 90, "reading >>>", 24),
        {"type": "qr", "x": 60, "y": 130, "w": 260, "h": 260, "rotation": 0,
         "props": {"data": "qllabel test", "ec": "M"}},
        {"type": "barcode", "x": 540, "y": 440, "w": 520, "h": 150, "rotation": 0,
         "props": {"data": "QL700-62x100", "symbology": "code128", "show_text": True}},
        t(60, 410, 300, 120, "62 x 100 mm\n300 dpi", 18),
    ])
