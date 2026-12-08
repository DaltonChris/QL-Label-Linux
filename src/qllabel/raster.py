"""Brother QL raster command encoder (QL-700 flavour).

Command bytes follow Brother's published "QL-700 Raster Command Reference".
"""
from __future__ import annotations

import struct
from typing import Sequence

from .media import ROW_BYTES, Media

INVALIDATE = b"\x00" * 200        # flush any half-received command
INIT = b"\x1b\x40"                # ESC @
STATUS_REQUEST = b"\x1b\x69\x53"  # ESC i S -> 32 byte reply
PRINT_PAGE = b"\x0c"
PRINT_LAST = b"\x1a"              # print + feed/cut

MEDIA_CONTINUOUS = 0x0A
MEDIA_DIE_CUT = 0x0B


def packbits(data: bytes) -> bytes:
    """TIFF/PackBits encoder (the compression the QL raster mode expects)."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        run = 1
        while i + run < n and run < 128 and data[i + run] == data[i]:
            run += 1
        if run >= 2:
            out.append(257 - run)
            out.append(data[i])
            i += run
        else:
            start = i
            i += 1
            while i < n and i - start < 128 and not (i + 1 < n and data[i] == data[i + 1]):
                i += 1
            out.append(i - start - 1)
            out.extend(data[start:i])
    return bytes(out)


def unpackbits(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        c = data[i]
        i += 1
        if c < 128:
            out.extend(data[i:i + c + 1])
            i += c + 1
        elif c > 128:
            out.extend(bytes([data[i]]) * (257 - c))
            i += 1
    return bytes(out)


def print_info(media: Media, n_rows: int, first_page: bool, *, quality: bool = True) -> bytes:
    """ESC i z - print information (media type/size, raster line count).

    ``quality`` sets the QL-series "give priority to print quality" flag.
    """
    flags = 0x80 | 0x02 | 0x04 | 0x08  # valid: media type, width, length
    if quality:
        flags |= 0x40                  # give priority to print quality
    mtype = MEDIA_DIE_CUT if media.die_cut else MEDIA_CONTINUOUS
    return (b"\x1b\x69\x7a" + bytes([flags, mtype, media.tape_mm, media.length_mm])
            + struct.pack("<I", n_rows) + bytes([0 if first_page else 1, 0]))


def build_job(pages: Sequence[Sequence[bytes]], media: Media, *, auto_cut: bool = True,
              compress: bool = False, expanded_mode: bool = False, high_resolution: bool = False,
              quality: bool = True, include_reset: bool = True) -> bytes:
    """Encode one or more pages (each a list of 90-byte raster rows).

    Default is the minimal command set the QL-700 accepts: no compression and no
    expanded-mode command.  ``high_resolution`` sets the QL-700's 600 dpi feed
    mode (ESC i K bit 6), which requires twice as many raster rows.
    """
    out = bytearray()
    if include_reset:
        out += INVALIDATE + INIT
    for idx, rows in enumerate(pages):
        out += print_info(media, len(rows), first_page=(idx == 0), quality=quality)
        out += b"\x1b\x69\x4d" + bytes([0x40 if auto_cut else 0x00])       # ESC i M  auto cut
        out += b"\x1b\x69\x41" + bytes([1])                                # ESC i A  cut every label
        if expanded_mode or high_resolution:
            flags = (0x08 if auto_cut else 0x00) | (0x40 if high_resolution else 0x00)
            out += b"\x1b\x69\x4b" + bytes([flags])                        # ESC i K  cut/high-res
        out += b"\x1b\x69\x64" + struct.pack("<H", 0)                      # ESC i d  margin 0 (die-cut)
        if compress:
            out += b"M\x02"                                                  # TIFF/PackBits mode
        for row in rows:
            if len(row) != ROW_BYTES:
                raise ValueError(f"raster row must be {ROW_BYTES} bytes, got {len(row)}")
            if compress:
                payload = packbits(row)
                out += b"g\x00" + bytes([len(payload)]) + payload
            else:
                out += b"g\x00" + bytes([ROW_BYTES]) + bytes(row)
        out += PRINT_LAST if idx == len(pages) - 1 else PRINT_PAGE
    return bytes(out)
