"""High-level printing: open transport, verify media, send job, wait for completion."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence

from .media import Media
from .raster import INIT, INVALIDATE, STATUS_REQUEST, build_job
from .settings import Settings
from .status import ST_COMPLETED, ST_ERROR, Status, parse_status
from .transport import FileTransport, Transport, UsbTransport

MEDIA_DIE_CUT = 0x0B
MEDIA_CONTINUOUS = 0x0A

Progress = Optional[Callable[[float, str], None]]


class PrinterError(Exception):
    pass


@dataclass
class PrintResult:
    pages_sent: int
    pages_confirmed: int


def open_transport(settings: Settings) -> Transport:
    if settings.backend == "file":
        return FileTransport(settings.device_path)
    return UsbTransport(settings.vendor_id, settings.product_id)


def _drain(t: Transport) -> None:
    for _ in range(10):
        if not t.read(64, 100):
            return


def read_status(t: Transport, timeout_s: float = 3.0) -> Status:
    t.write(INVALIDATE + INIT)
    _drain(t)
    t.write(STATUS_REQUEST)
    buf = b""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        buf += t.read(64, 300)
        i = buf.find(b"\x80\x20")
        if i >= 0 and len(buf) - i >= 32:
            try:
                return parse_status(buf[i:i + 32])
            except ValueError as e:
                raise PrinterError(str(e)) from e
    raise PrinterError("No status reply from the printer. Is it switched on, and is the Editor Lite LED off?")


def query_status(settings: Settings, factory=open_transport) -> Status:
    with factory(settings) as t:
        return read_status(t)


def verify_media(status: Status, media: Media) -> None:
    if status.errors:
        raise PrinterError("Printer reports: " + ", ".join(status.errors))
    want_type = MEDIA_DIE_CUT if media.die_cut else MEDIA_CONTINUOUS
    ok = status.media_width == media.tape_mm and status.media_type == want_type
    if media.die_cut:
        ok = ok and status.media_length == media.length_mm
    if not ok:
        raise PrinterError(f"The printer has {status.media_text} loaded, but this label needs {media.name}. "
                           "Load the right roll (or disable 'verify loaded media' in Settings).")


def print_pages(pages: Sequence[Sequence[bytes]], media: Media, settings: Settings,
                progress: Progress = None, factory=open_transport) -> PrintResult:
    if not pages:
        raise PrinterError("Nothing to print")
    job = build_job(pages, media, auto_cut=settings.auto_cut, compress=settings.use_compression,
                    high_resolution=settings.high_resolution, include_reset=False)
    note = progress or (lambda f, m: None)
    note(0.0, "Connecting to printer...")
    with factory(settings) as t:
        status = read_status(t)
        if settings.check_media:
            verify_media(status, media)
        elif status.errors:
            raise PrinterError("Printer reports: " + ", ".join(status.errors))
        note(0.1, "Sending job...")
        t.write(job)
        note(0.5, "Printing...")
        confirmed, buf = 0, b""
        deadline = time.monotonic() + 20 + 8 * len(pages)
        while confirmed < len(pages) and time.monotonic() < deadline:
            buf += t.read(64, 500)
            while len(buf) >= 32:
                block, buf = buf[:32], buf[32:]
                try:
                    st = parse_status(block)
                except ValueError:
                    buf = b""
                    break
                if st.status_type == ST_ERROR:
                    raise PrinterError("Printer error: " + (", ".join(st.errors) or "unknown")
                                       + f"\n[status: {st.raw_hex}]")
                if st.status_type == ST_COMPLETED:
                    confirmed += 1
                    note(0.5 + 0.5 * confirmed / len(pages), f"Printed {confirmed}/{len(pages)}")
    note(1.0, "Done")
    return PrintResult(len(pages), confirmed)
