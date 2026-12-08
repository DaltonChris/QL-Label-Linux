"""Inline SVG icon set used across the interface.

Icons are rendered on demand from a small path library, which keeps the app
free of binary icon assets and lets every icon be recoloured for its context.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_DATA = Path(__file__).resolve().parent.parent / "data"

# Lucide-style 24 x 24 outline icons (stroke-based).
_PATHS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "folder": '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.5h7.5A2.5 2.5 0 0 1 21 10v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "save": '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v5h7V3"/><path d="M8 21v-7h8v7"/>',
    "undo": '<path d="M8 5L4 9l4 4"/><path d="M4 9h9a5 5 0 0 1 0 10h-3"/>',
    "redo": '<path d="M16 5l4 4-4 4"/><path d="M20 9h-9a5 5 0 0 0 0 10h3"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "trash": '<path d="M4 6h16M9 6V4h6v2M6.5 6l.8 14h9.4l.8-14M10 10v6M14 10v6"/>',
    "text": '<path d="M5 5h14M12 5v14"/>',
    "qr": '<rect x="3.5" y="3.5" width="6.5" height="6.5" rx="1"/><rect x="14" y="3.5" width="6.5" height="6.5" rx="1"/><rect x="3.5" y="14" width="6.5" height="6.5" rx="1"/><path d="M14 14h3v3h-3zM18.5 14H21v2M14 19h2v2h-2M19 18h2v3h-2"/>',
    "barcode": '<path d="M4 5v14M7.2 5v14M9.6 5v9M12.4 5v14M15.2 5v9M18 5v14M20.4 5v14"/>',
    "shape": '<rect x="3.5" y="4.5" width="12" height="12" rx="2"/><circle cx="16" cy="16" r="4.5"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="M21 15l-4.5-4.5L6 21"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 12.5l9 5 9-5"/><path d="M3 17l9 5 9-5"/>',
    "printer": '<path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M7 15h10v6H7z"/><path d="M6.5 12h.01"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1 1.56V21a2 2 0 1 1-4 0v-.09a1.7 1.7 0 0 0-1.1-1.56 1.7 1.7 0 0 0-1.88.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.56-1H3a2 2 0 1 1 0-4h.09A1.7 1.7 0 0 0 4.6 8.9a1.7 1.7 0 0 0-.34-1.88l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.7 1.7 0 0 0 9 4.6h.09A1.7 1.7 0 0 0 10.65 3.5a2 2 0 1 1 4 0 1.7 1.7 0 0 0 1.56 1.1 1.7 1.7 0 0 0 1.88-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.7 1.7 0 0 0 19.4 9v.09a1.7 1.7 0 0 0 1.56 1.56H21a2 2 0 1 1 0 4h-.09a1.7 1.7 0 0 0-1.51 1z"/>',
    "check": '<path d="M20 6L9 17l-5-5"/>',
    "check-circle": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.7 2.7L16 9.5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "alert": '<path d="M10.3 4.2L2.5 18a2 2 0 0 0 1.7 3h15.6a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
    "zoom-in": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M8 11h6M11 8v6"/>',
    "zoom-out": '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3M8 11h6"/>',
    "fit": '<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
    "arrow-up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "arrow-down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "align-h": '<path d="M12 3v18"/><rect x="4" y="7" width="16" height="4" rx="1"/><rect x="6.5" y="15" width="11" height="4" rx="1"/>',
    "align-v": '<path d="M3 12h18"/><rect x="7" y="4" width="4" height="16" rx="1"/><rect x="15" y="6.5" width="4" height="11" rx="1"/>',
    "usb": '<path d="M9 4v5M15 4v5M7 9h10v4a5 5 0 0 1-10 0zM12 18v3"/>',
    "tag": '<path d="M3 12V5a2 2 0 0 1 2-2h7l9 9-9 9-9-9z"/><circle cx="8" cy="8" r="1.2"/>',
    "rotate": '<path d="M20 8a8 8 0 1 0 .5 7"/><path d="M20 3v5h-5"/>',
    "file": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v5h5"/>',
    "table": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14.5h18M9.5 4v16M15.5 4v16"/>',
    "sparkles": '<path d="M12 3l1.6 4.7L18 9.3l-4.4 1.6L12 15.6l-1.6-4.7L6 9.3l4.4-1.6z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    "grid": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18M15 3v18"/>',
    "cursor": '<path d="M5 3l7 17 2.2-6.8L21 11z"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "chevron-right": '<path d="M9 6l6 6-6 6"/>',
    "chevron-down": '<path d="M6 9l6 6 6-6"/>',
    "scissors": '<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><path d="M8.2 7.6L20 19M8.2 16.4L20 5"/>',
    "split": '<path d="M12 3v18"/><path d="M7 8l-4 4 4 4M17 8l4 4-4 4"/>',
    "monitor": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>',
    "wine": '<path d="M8 3h8l-1 11a3 3 0 0 1-6 0z"/><path d="M12 17v4M8 21h8"/>',
    "package": '<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/><path d="M3.3 8.2L12 13l8.7-4.8M12 13v8"/>',
}


@lru_cache(maxsize=512)
def icon(name: str, color: str = "#475569", size: int = 20) -> QIcon:
    """Return a crisply rendered icon at the requested logical size."""
    body = _PATHS.get(name, _PATHS["cursor"])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )
    return QIcon(pixmap_from_svg(svg, size))


@lru_cache(maxsize=64)
def pixmap_from_svg(svg: str, size: int = 32) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2.0)
    return pixmap


@lru_cache(maxsize=8)
def app_pixmap(size: int = 64) -> QPixmap:
    """The application logo, rendered from the packaged SVG."""
    path = _DATA / "qllabel.svg"
    try:
        svg = path.read_text(encoding="utf-8")
    except OSError:
        return QPixmap()
    return pixmap_from_svg(svg, size)
