"""Print a standard 4 x 6 inch shipping label across two 62 x 100 mm labels.

Carriers normally supply shipping labels as a 4 x 6 inch (101.6 x 152.4 mm)
PDF or image, but the QL-700 in this project is set up for 62 x 100 mm
die-cut stock.  A 4 x 6 label cannot fit on one 62 mm wide label, so this
module splits it into two pieces, scales each piece to fill the available
area, and prints the pieces in order (page 1 = top/left half, page 2 =
bottom/right half).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional, Union

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from .media import DEFAULT_MEDIA, DPI, MEDIA, Media
from .printer import PrintResult, print_pages
from .render import image_to_rows, qimage_to_gray
from .settings import Settings

#: Physical size of a standard shipping label in millimetres (4 x 6 inches).
SHIPPING_LABEL_MM = (101.6, 152.4)

Source = Union[str, "os.PathLike[str]", QImage, QPixmap, bytes, bytearray]


class ShippingLabelError(ValueError):
    """Raised when a shipping label cannot be loaded or split."""


def _pdf_image(path: Path, dpi: int, page_index: int) -> QImage:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:                       # pragma: no cover - dependency is declared
        raise ShippingLabelError(
            "PDF input needs the pypdfium2 package. Install it with 'pip install pypdfium2', "
            "or save the shipping label as a PNG/JPG first."
        ) from exc

    try:
        pdf = pdfium.PdfDocument(str(path))
        if len(pdf) <= page_index:
            raise ShippingLabelError(f"{path.name} has no page {page_index + 1}")
        page = pdf[page_index]
        bitmap = page.render(scale=dpi / 72.0)
        arr = np.asarray(bitmap.to_numpy())
    except ShippingLabelError:
        raise
    except Exception as exc:
        raise ShippingLabelError(f"Could not read PDF {path.name}: {exc}") from exc

    if arr.ndim == 2:
        fmt = QImage.Format.Format_Grayscale8
    elif arr.shape[2] == 3:
        fmt = QImage.Format.Format_BGR888
    elif arr.shape[2] == 4:
        fmt = QImage.Format.Format_ARGB32
    else:
        raise ShippingLabelError(f"Unsupported PDF pixel format from {path.name}")

    arr = np.ascontiguousarray(arr)
    h, w = arr.shape[:2]
    img = QImage(arr.tobytes(), w, h, arr.strides[0], fmt)
    return img.copy()


def load_shipping_label(source: Source, *, dpi: int = DPI, page_index: int = 0) -> QImage:
    """Load a 4 x 6 shipping label from a PDF, image file, image bytes or QImage.

    PDFs are rendered at ``dpi`` (300 by default).  Only ``page_index`` is used.
    """
    if isinstance(source, QImage):
        if source.isNull():
            raise ShippingLabelError("The shipping label image is empty")
        return source.copy()
    if isinstance(source, QPixmap):
        return load_shipping_label(source.toImage())

    if isinstance(source, (bytes, bytearray)):
        img = QImage.fromData(bytes(source))
        if img.isNull():
            raise ShippingLabelError("Could not decode the shipping label image data")
        return img

    try:
        path = Path(os.fspath(source))
    except TypeError as exc:
        raise ShippingLabelError(f"Unsupported shipping label source: {type(source).__name__}") from exc

    if not path.exists():
        raise ShippingLabelError(f"Shipping label not found: {path}")
    if path.suffix.lower() == ".pdf":
        return _pdf_image(path, dpi, page_index)

    img = QImage(str(path))
    if img.isNull():
        raise ShippingLabelError(f"Could not read image {path.name} (try PNG, JPG or PDF)")
    return img


def _canvas_size(media: Media, orientation: str, feed_scale: int = 1) -> tuple[int, int]:
    if orientation == "landscape":
        return media.printable_h * feed_scale, media.printable_w
    return media.printable_w, media.printable_h * feed_scale


def _find_safe_split(gray: np.ndarray, axis: str, length: int, max_shift: float = 0.12) -> int:
    """Find a low-ink row/column near the middle so a barcode is not cut in half."""
    dark = gray < 200
    profile = dark.sum(axis=1) if axis == "y" else dark.sum(axis=0)
    other = gray.shape[1] if axis == "y" else gray.shape[0]
    # A few dark pixels (a border line, for example) still count as blank.
    blank = profile <= max(2, int(other * 0.02))
    mid = length // 2
    span = max(2, int(length * max_shift))
    lo, hi = max(1, mid - span), min(length - 1, mid + span)
    min_gap = max(2, length // 500)

    runs: List[tuple[int, int]] = []
    start = None
    for i in range(lo, hi):
        if blank[i]:
            if start is None:
                start = i
        elif start is not None:
            if i - start >= min_gap:
                runs.append((start, i))
            start = None
    if start is not None and hi - start >= min_gap:
        runs.append((start, hi))

    if not runs:
        return mid

    def split_point(run: tuple[int, int]) -> int:
        a, b = run
        inset = min(4, max(1, (b - a) // 4))
        if mid < a:
            return a + inset
        if mid >= b:
            return b - inset
        return mid

    run = min(runs, key=lambda r: abs(split_point(r) - mid))
    return max(1, min(length - 1, split_point(run)))


def _split_axis(width: int, height: int, pieces: int, overlap_px: int,
                gray: Optional[np.ndarray] = None,
                safe_split: bool = True) -> tuple[List[tuple[int, int, int, int]], str]:
    """Return source rectangles in printing order and the split axis."""
    if pieces <= 1:
        return [(0, 0, width, height)], ("y" if height >= width else "x")

    axis = "y" if height >= width else "x"
    length = height if axis == "y" else width
    if pieces == 2:
        split = length // 2
        if safe_split and gray is not None:
            split = _find_safe_split(gray, axis, length)
        bounds = [(0, min(length, split + overlap_px)),
                  (max(0, split - overlap_px), length)]
    else:
        bounds = []
        for i in range(pieces):
            start = round(i * length / pieces)
            end = round((i + 1) * length / pieces)
            if i > 0:
                start = max(0, start - overlap_px)
            if i < pieces - 1:
                end = min(length, end + overlap_px)
            bounds.append((start, end))

    rects: List[tuple[int, int, int, int]] = []
    for start, end in bounds:
        if axis == "y":
            rects.append((0, start, width, max(1, end - start)))
        else:
            rects.append((start, 0, max(1, end - start), height))
    return rects, axis


def _page_box(rects: List[tuple[int, int, int, int]], axis: str,
              width: int, height: int) -> tuple[int, int]:
    if axis == "y":
        return width, max(r[3] for r in rects)
    return max(r[2] for r in rects), height


def _fit(box_w: int, box_h: int, media: Media) -> tuple[str, int, int, float]:
    scale_l = min(media.printable_h / box_w, media.printable_w / box_h)
    scale_p = min(media.printable_w / box_w, media.printable_h / box_h)
    orientation = "landscape" if scale_l >= scale_p else "portrait"
    cw0, ch0 = _canvas_size(media, orientation)
    return orientation, cw0, ch0, min(cw0 / box_w, ch0 / box_h)


def split_shipping_label(source: Source, media: Union[str, Media] = DEFAULT_MEDIA,
                         *, pieces: int = 2, overlap_mm: float = 0.0,
                         dpi: int = DPI, page_index: int = 0,
                         high_resolution: bool = False,
                         safe_split: bool = True) -> List[QImage]:
    """Split a shipping label into label-sized canvas images.

    Each returned image is already the exact canvas for ``media`` (landscape
    or portrait, whichever gives the larger print).  For a standard portrait
    4 x 6 label, two landscape 62 x 100 canvases are returned: the first is the
    top half and the second is the bottom half.

    ``overlap_mm`` duplicates a little content either side of the join, which
    can help when lining up the two physical labels on a parcel.
    ``high_resolution`` doubles the feed-direction canvas (600 dpi mode).
    ``safe_split`` moves the join to the nearest whitespace so a barcode or
    line of text is not cut in half.
    """
    media_spec = MEDIA[media] if isinstance(media, str) else media
    if pieces < 1:
        raise ShippingLabelError("pieces must be at least 1")

    fs = 2 if high_resolution else 1
    # PDFs are vector data: render at the higher feed resolution so the extra
    # rows contain real detail rather than interpolation.
    img = load_shipping_label(source, dpi=dpi * fs, page_index=page_index)
    width, height = img.width(), img.height()

    # Overlap is expressed in physical millimetres, assuming the standard
    # 6 inch long side.  Convert it to source pixels.
    long_px = max(width, height)
    overlap_px = round(overlap_mm * long_px / SHIPPING_LABEL_MM[1]) if overlap_mm > 0 else 0

    gray = qimage_to_gray(img) if safe_split and pieces == 2 else None
    rects, axis = _split_axis(width, height, pieces, overlap_px, gray, safe_split)

    # Both pages use the same scale and page box so content lines up when the
    # labels are joined, even when a safe split makes the two pieces unequal.
    box_w, box_h = _page_box(rects, axis, width, height)
    orientation, cw0, ch0, scale = _fit(box_w, box_h, media_spec)

    # A safe split far from the middle would shrink the whole label. If it
    # costs more than 12% scale, use the exact middle instead.
    if safe_split and pieces == 2 and gray is not None:
        mid_rects, _ = _split_axis(width, height, pieces, overlap_px, None, False)
        mbw, mbh = _page_box(mid_rects, axis, width, height)
        _, _, _, mid_scale = _fit(mbw, mbh, media_spec)
        if scale < mid_scale * 0.88:
            rects, box_w, box_h = mid_rects, mbw, mbh
            orientation, cw0, ch0, scale = _fit(box_w, box_h, media_spec)

    cw, ch = _canvas_size(media_spec, orientation, fs)

    pages: List[QImage] = []
    for idx, (x, y, pw, ph) in enumerate(rects):
        dw, dh = pw * scale, ph * scale
        if orientation == "landscape":
            dw *= fs
        else:
            dh *= fs

        if pieces == 2 and axis == "y":
            tx = (cw - dw) / 2
            ty = ch - dh if idx == 0 else 0.0       # seam at bottom/top edge
        elif pieces == 2:
            tx = cw - dw if idx == 0 else 0.0       # seam at right/left edge
            ty = (ch - dh) / 2
        else:
            tx, ty = (cw - dw) / 2, (ch - dh) / 2

        canvas = QImage(cw, ch, QImage.Format.Format_ARGB32)
        canvas.fill(QColor(255, 255, 255))
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(QRectF(tx, ty, dw, dh), img, QRectF(x, y, pw, ph))
        painter.end()
        canvas.setText("qllabel_orientation", orientation)
        pages.append(canvas)
    return pages


def shipping_label_pages(source: Source, settings: Optional[Settings] = None,
                         media: Union[str, Media] = DEFAULT_MEDIA, *,
                         pieces: int = 2, overlap_mm: float = 0.0,
                         copies: int = 1, dpi: int = DPI,
                         page_index: int = 0, safe_split: bool = True) -> List[List[bytes]]:
    """Return printer-ready raster rows for each part of a shipping label."""
    settings = settings or Settings.load()
    media_spec = MEDIA[media] if isinstance(media, str) else media
    pages: List[List[bytes]] = []
    for canvas in split_shipping_label(source, media_spec, pieces=pieces, overlap_mm=overlap_mm,
                                       dpi=dpi, page_index=page_index,
                                       high_resolution=bool(settings.high_resolution),
                                       safe_split=safe_split):
        orientation = str(canvas.text("qllabel_orientation") or "landscape")
        pages.append(image_to_rows(canvas, media_spec, settings, orientation))
    return pages * max(1, copies)


def print_shipping_label(source: Source, settings: Optional[Settings] = None,
                         media: Union[str, Media] = DEFAULT_MEDIA, *,
                         pieces: int = 2, overlap_mm: float = 0.0,
                         copies: int = 1, dpi: int = DPI, page_index: int = 0,
                         safe_split: bool = True, progress=None, factory=None) -> PrintResult:
    """Split and print a shipping label, returning the usual print result.

    Example::

        from qllabel.shipping import print_shipping_label
        print_shipping_label("label.pdf")          # two 62 x 100 labels
    """
    settings = settings or Settings.load()
    media_spec = MEDIA[media] if isinstance(media, str) else media
    pages = shipping_label_pages(source, settings, media_spec, pieces=pieces,
                                 overlap_mm=overlap_mm, copies=copies, dpi=dpi,
                                 page_index=page_index, safe_split=safe_split)
    kwargs = {}
    if factory is not None:
        kwargs["factory"] = factory
    return print_pages(pages, media_spec, settings, progress, **kwargs)


def save_shipping_preview(source: Source, output_prefix: Union[str, os.PathLike[str]],
                          media: Union[str, Media] = DEFAULT_MEDIA, *,
                          pieces: int = 2, overlap_mm: float = 0.0, dpi: int = DPI,
                          page_index: int = 0, safe_split: bool = True) -> List[Path]:
    """Save each part as ``<prefix>-1.png``, ``<prefix>-2.png`` and return the paths."""
    prefix = Path(output_prefix)
    paths: List[Path] = []
    for idx, img in enumerate(split_shipping_label(source, media, pieces=pieces, overlap_mm=overlap_mm,
                                                   dpi=dpi, page_index=page_index,
                                                   safe_split=safe_split), start=1):
        path = prefix.with_name(f"{prefix.name}-{idx}.png")
        if not img.save(str(path)):
            raise ShippingLabelError(f"Could not write preview {path}")
        paths.append(path)
    return paths
