"""User settings stored as JSON under ~/.config/qllabel."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Optional


SETTINGS_VERSION = 2     # v2 disables the experimental 600 dpi mode once on upgrade


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / "qllabel"


@dataclass
class Settings:
    backend: str = "usb"                 # "usb" (libusb) or "file" (/dev/usb/lpN)
    device_path: str = "/dev/usb/lp0"
    vendor_id: int = 0x04F9
    product_id: int = 0x2042             # QL-700
    auto_cut: bool = True
    use_compression: bool = False        # PackBits; NOT supported by the QL-700
    high_resolution: bool = False        # 600 dpi in the feed direction (QL-700 expanded mode)
    check_media: bool = True
    rotate_180: bool = False             # flip output if it prints upside-down
    mirror_design: bool = True           # flip design left-right; the QL-700 needs this to read correctly
    threshold: int = 128                 # grey level below which a dot is black
    settings_version: int = SETTINGS_VERSION

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Settings":
        path = path or config_dir() / "settings.json"
        s = cls()
        version = 1
        try:
            data = json.loads(path.read_text())
            try:
                version = int(data.get("settings_version", 1))
            except (TypeError, ValueError):
                version = 1
            names = {f.name for f in fields(cls)}
            for k, v in data.items():
                if k in names:
                    setattr(s, k, v)
        except (OSError, ValueError):
            pass
        if version < SETTINGS_VERSION:
            # The 0.2.1/0.2.2 600 dpi mode is experimental and printed
            # half-length on at least one QL-700, so opt everyone back out once.
            s.high_resolution = False
        s.settings_version = SETTINGS_VERSION
        return s

    def save(self, path: Optional[Path] = None) -> None:
        path = path or config_dir() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2))
