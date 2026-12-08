"""Parser for the 32-byte status reply of Brother QL printers."""
from __future__ import annotations

from dataclasses import dataclass, field

ERR1 = {0: "No media loaded", 1: "End of media", 2: "Cutter jam", 7: "Fan motor error"}
ERR2 = {0: "Wrong/replace media", 1: "Expansion buffer full", 2: "Communication error",
        3: "Communication buffer full", 4: "Cover open", 5: "Cancelled",
        6: "Media cannot be fed", 7: "System error"}
MEDIA_TYPES = {0x00: "none", 0x0A: "continuous", 0x0B: "die-cut"}

ST_REPLY, ST_COMPLETED, ST_ERROR, ST_NOTIFY, ST_PHASE = 0x00, 0x01, 0x02, 0x05, 0x06


@dataclass
class Status:
    media_width: int
    media_type: int
    media_length: int
    status_type: int
    phase: int
    errors: list = field(default_factory=list)
    raw: bytes = b""

    @property
    def raw_hex(self) -> str:
        return self.raw.hex(" ")

    @property
    def media_text(self) -> str:
        if self.media_width == 0:
            return "no media"
        kind = MEDIA_TYPES.get(self.media_type, f"type 0x{self.media_type:02x}")
        size = f"{self.media_width} mm" + (f" x {self.media_length} mm" if self.media_length else "")
        return f"{size} {kind}"


def parse_status(data: bytes) -> Status:
    if len(data) < 32 or data[0] != 0x80:
        raise ValueError("not a valid 32-byte printer status block")
    errors = [t for b, t in ERR1.items() if data[8] & (1 << b)]
    errors += [t for b, t in ERR2.items() if data[9] & (1 << b)]
    return Status(media_width=data[10], media_type=data[11], media_length=data[17],
                  status_type=data[18], phase=data[19], errors=errors, raw=bytes(data[:32]))
