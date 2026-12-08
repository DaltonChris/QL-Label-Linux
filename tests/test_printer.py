import pytest

from qllabel.media import MEDIA, ROW_BYTES
from qllabel.printer import PrinterError, print_pages, query_status, read_status, verify_media
from qllabel.settings import Settings
from qllabel.status import parse_status
from qllabel.transport import Transport


def status_block(width=62, mtype=0x0B, length=100, stype=0x00, err1=0, err2=0):
    b = bytearray(32)
    b[0], b[1], b[2], b[3] = 0x80, 0x20, 0x42, 0x34
    b[8], b[9], b[10], b[11], b[17], b[18] = err1, err2, width, mtype, length, stype
    return bytes(b)


class FakeTransport(Transport):
    def __init__(self, loaded=None, completions=1, error_after=False):
        self.written = bytearray()
        self.queue = []
        self.loaded = loaded if loaded is not None else status_block()
        self.completions = completions
        self.error_after = error_after

    def write(self, data):
        self.written += data
        if data.endswith(b"\x1b\x69\x53"):
            self.queue.append(self.loaded)
        elif data.endswith((b"\x1a",)):
            if self.error_after:
                self.queue.append(status_block(stype=0x02, err2=0x10))
            else:
                self.queue += [status_block(stype=0x01)] * self.completions

    def read(self, size, timeout_ms):
        return self.queue.pop(0) if self.queue else b""

    def close(self):
        pass


def pages(n=1):
    return [[bytes([0xFF]) * ROW_BYTES] * 5 for _ in range(n)]


def test_parse_status():
    st = parse_status(status_block())
    assert (st.media_width, st.media_type, st.media_length) == (62, 0x0B, 100)
    assert "62 mm x 100 mm die-cut" in st.media_text
    assert parse_status(status_block(err1=1)).errors == ["No media loaded"]


def test_print_ok():
    ft = FakeTransport(completions=2)
    res = print_pages(pages(2), MEDIA["62x100"], Settings(), factory=lambda s: ft)
    assert (res.pages_sent, res.pages_confirmed) == (2, 2)
    assert bytes(ft.written).count(b"\x1b\x69\x7a") == 2


def test_wrong_media_blocks_print():
    ft = FakeTransport(loaded=status_block(width=29, mtype=0x0A, length=0))
    with pytest.raises(PrinterError, match="loaded"):
        print_pages(pages(), MEDIA["62x100"], Settings(), factory=lambda s: ft)
    assert b"\x1b\x69\x7a" not in bytes(ft.written)      # nothing was sent


def test_media_check_can_be_disabled():
    ft = FakeTransport(loaded=status_block(width=29, mtype=0x0A, length=0))
    s = Settings(check_media=False)
    res = print_pages(pages(), MEDIA["62x100"], s, factory=lambda s_: ft)
    assert res.pages_sent == 1


def test_printer_error_surfaces():
    ft = FakeTransport(error_after=True)
    with pytest.raises(PrinterError, match="Cover open"):
        print_pages(pages(), MEDIA["62x100"], Settings(), factory=lambda s: ft)


def test_no_reply_gives_helpful_error():
    class Silent(FakeTransport):
        def write(self, data):
            self.written += data
    import qllabel.printer as pr
    with pytest.raises(PrinterError, match="Editor Lite"):
        pr.read_status(Silent(), timeout_s=0.3)


def test_query_status():
    ft = FakeTransport()
    st = query_status(Settings(), factory=lambda s: ft)
    assert st.media_width == 62
