import os
import random
import struct

from qllabel.media import MEDIA, ROW_BYTES
from qllabel.raster import INIT, INVALIDATE, build_job, packbits, print_info, unpackbits


def test_packbits_roundtrip_random():
    rnd = random.Random(1)
    for _ in range(500):
        n = rnd.randint(0, 200)
        kind = rnd.random()
        if kind < 0.3:
            data = bytes(rnd.choice([0, 255]) for _ in range(n))
        elif kind < 0.6:
            data = bytes([rnd.randint(0, 3)] * n)
        else:
            data = os.urandom(n)
        assert unpackbits(packbits(data)) == data


def test_packbits_known():
    assert packbits(b"\x00" * 90) == bytes([257 - 90 & 0xFF, 0]) or packbits(b"\x00" * 90) == b"\xa7\x00"
    assert packbits(b"\x01\x02\x03") == b"\x02\x01\x02\x03"


def test_print_info_62x100():
    pi = print_info(MEDIA["62x100"], 1109, True)
    assert pi[:3] == b"\x1b\x69\x7a"
    assert pi[3] == 0xCE            # valid flags + print-quality priority
    assert pi[4] == 0x0B            # die-cut
    assert pi[5] == 62 and pi[6] == 100
    assert struct.unpack("<I", pi[7:11])[0] == 1109
    assert pi[11] == 0              # first page


def test_job_structure():
    m = MEDIA["62x100"]
    blank = bytes(ROW_BYTES)
    full = bytes([0xFF]) * ROW_BYTES
    job = build_job([[blank, full, blank]], m)
    assert job.startswith(INVALIDATE + INIT)
    assert job.endswith(b"\x1a")
    # every row is sent as a g command; blank rows use the same uncompressed form
    assert job.count(b"g\x00") == 3
    # multi page: first page ends with 0x0c, second page flagged 'not first'
    job2 = build_job([[full], [full]], m, include_reset=False)
    assert job2.count(b"\x1b\x69\x7a") == 2
    assert b"\x0c" in job2 and job2.endswith(b"\x1a")


def test_high_resolution_mode():
    m = MEDIA["62x100"]
    blank = bytes(ROW_BYTES)
    job = build_job([[blank]], m, high_resolution=True, include_reset=False)
    assert job[3] == 0xCE                                  # quality flag still set
    assert b"\x1b\x69\x4b\x48" in job                      # cut at end + 600 dpi
    job = build_job([[blank]], m, auto_cut=False, high_resolution=True, include_reset=False)
    assert b"\x1b\x69\x4b\x40" in job                      # 600 dpi, no cut


def test_rows_must_be_90_bytes():
    import pytest
    with pytest.raises(ValueError):
        build_job([[b"\x00" * 10]], MEDIA["62x100"])


def test_uncompressed_row_encoding():
    full = bytes([0xAA]) * ROW_BYTES
    job = build_job([[full]], MEDIA["62x100"], compress=False, include_reset=False)
    assert b"g\x00\x5a" + full in job


def decode_job(job: bytes):
    """Independent mini-parser for the command stream; returns list of pages (list of rows)."""
    i = 200
    assert job[:200] == b"\x00" * 200
    assert job[i:i + 2] == b"\x1b\x40"
    i += 2
    pages, rows, expected, compressed = [], [], None, False
    while i < len(job):
        c = job[i]
        if job[i:i + 3] == b"\x1b\x69\x7a":
            expected = struct.unpack("<I", job[i + 7:i + 11])[0]
            i += 13
        elif job[i:i + 3] in (b"\x1b\x69\x4d", b"\x1b\x69\x41", b"\x1b\x69\x4b"):
            i += 4
        elif job[i:i + 3] == b"\x1b\x69\x64":
            i += 5
        elif c == ord("M"):
            compressed = job[i + 1] == 0x02
            i += 2
        elif c == ord("Z"):
            rows.append(bytes(ROW_BYTES))
            i += 1
        elif job[i:i + 2] == b"g\x00":
            n = job[i + 2]
            payload = job[i + 3:i + 3 + n]
            rows.append(unpackbits(payload) if compressed else payload)
            i += 3 + n
        elif c in (0x0C, 0x1A):
            assert len(rows) == expected
            pages.append(rows)
            rows = []
            i += 1
        else:
            raise AssertionError(f"unexpected byte {c:#x} at {i}")
    return pages


def test_decode_roundtrip_random_pages():
    rnd = random.Random(7)
    m = MEDIA["62x100"]
    pages = [[bytes(rnd.choice([0, 0, 0xFF, rnd.randint(0, 255)]) for _ in range(ROW_BYTES)) if rnd.random() < 0.8
              else bytes(ROW_BYTES) for _ in range(300)] for _ in range(3)]
    for compress in (True, False):
        assert decode_job(build_job(pages, m, compress=compress)) == pages
