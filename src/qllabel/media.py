"""Label media definitions for the Brother QL-700 (300 dpi, 720-pin head)."""
from __future__ import annotations

from dataclasses import dataclass

DPI = 300
DOTS_PER_MM = DPI / 25.4
HEAD_PINS = 720                 # print head width in dots
ROW_BYTES = HEAD_PINS // 8      # 90 bytes per raster line


def mm_to_dots(mm: float) -> int:
    return round(mm * DOTS_PER_MM)


def dots_to_mm(dots: float) -> float:
    return dots / DOTS_PER_MM


@dataclass(frozen=True)
class Media:
    key: str
    name: str
    tape_mm: int         # tape width
    length_mm: int       # label length (die-cut)
    printable_w: int     # printable dots across the tape
    printable_h: int     # printable dots along the feed direction

    @property
    def die_cut(self) -> bool:
        return self.length_mm > 0

    @property
    def left_offset(self) -> int:
        """Blank head pins to the left of the printable area."""
        return (HEAD_PINS - self.printable_w) // 2


MEDIA = {
    "62x100": Media("62x100", "62 x 100 mm die-cut (DK-11202)", 62, 100, 696, 1109),
    "62x29": Media("62x29", "62 x 29 mm die-cut", 62, 29, 696, 271),
}
DEFAULT_MEDIA = "62x100"
