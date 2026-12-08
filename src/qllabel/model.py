"""Label document model (pure data, JSON-serialisable). Units are printer dots @ 300 dpi."""
from __future__ import annotations

import datetime
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .media import DEFAULT_MEDIA, MEDIA, Media

FORMAT_VERSION = 1
ORIENTATIONS = ("landscape", "portrait")


@dataclass
class Document:
    media: str = DEFAULT_MEDIA
    orientation: str = "landscape"
    items: List[dict] = field(default_factory=list)

    @property
    def media_spec(self) -> Media:
        return MEDIA[self.media]

    def canvas_size(self) -> Tuple[int, int]:
        """(width, height) of the design canvas in dots."""
        m = self.media_spec
        if self.orientation == "landscape":
            return m.printable_h, m.printable_w
        return m.printable_w, m.printable_h

    def to_dict(self) -> dict:
        return {"format": "qllabel", "version": FORMAT_VERSION, "media": self.media,
                "orientation": self.orientation, "items": self.items}

    @classmethod
    def from_dict(cls, d: dict) -> "Document":
        if d.get("format") != "qllabel":
            raise ValueError("Not a qllabel document")
        if d.get("version", 1) > FORMAT_VERSION:
            raise ValueError("Document was created by a newer version of qllabel")
        media = d.get("media", DEFAULT_MEDIA)
        if media not in MEDIA:
            raise ValueError(f"Unknown media '{media}'")
        orient = d.get("orientation", "landscape")
        if orient not in ORIENTATIONS:
            raise ValueError(f"Unknown orientation '{orient}'")
        return cls(media=media, orientation=orient, items=list(d.get("items", [])))

    def save(self, path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "Document":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


_VAR = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def substitute(text: str, row: Optional[Dict[str, str]], index: int = 1) -> str:
    """Replace {{field}} placeholders. row=None leaves the text untouched (design time).
    Built-ins: {{date}} (ISO date) and {{n}} (1-based label number)."""
    if row is None or "{{" not in text:
        return text
    ctx = {"date": datetime.date.today().isoformat(), "n": str(index)}
    ctx.update(row)
    return _VAR.sub(lambda m: str(ctx.get(m.group(1), "")), text)
