from PySide6.QtCore import QRectF, QSizeF
from PySide6.QtGui import QColor, QImage, QPageSize, QPainter, QPdfWriter

from qllabel.media import MEDIA, ROW_BYTES
from qllabel.render import qimage_to_gray
from qllabel.settings import Settings
from qllabel.shipping import (ShippingLabelError, load_shipping_label, print_shipping_label,
                              save_shipping_preview, shipping_label_pages, split_shipping_label)


def make_label(width=1200, height=1800):
    """Synthetic 4 x 6 label with black bands at the top and bottom."""
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor(255, 255, 255))
    p = QPainter(img)
    p.fillRect(QRectF(0, 0, width, height * 0.08), QColor(0, 0, 0))
    p.fillRect(QRectF(0, height * 0.92, width, height * 0.08), QColor(0, 0, 0))
    p.fillRect(QRectF(width * 0.1, height * 0.45, width * 0.8, height * 0.1), QColor(0, 0, 0))
    p.end()
    return img


def ink(img):
    return int((qimage_to_gray(img) < 128).sum())


def test_portrait_split_uses_two_landscape_labels(qapp):
    pages = split_shipping_label(make_label(), MEDIA["62x100"])
    assert len(pages) == 2
    for page in pages:
        assert (page.width(), page.height()) == (1109, 696)
        assert page.text("qllabel_orientation") == "landscape"
        assert ink(page) > 1000


def test_landscape_source_uses_portrait_labels(qapp):
    pages = split_shipping_label(make_label(1800, 1200), MEDIA["62x100"])
    assert len(pages) == 2
    for page in pages:
        assert (page.width(), page.height()) == (696, 1109)
        assert page.text("qllabel_orientation") == "portrait"
        assert ink(page) > 1000


def test_high_resolution_split_and_rows(qapp):
    pages = split_shipping_label(make_label(), MEDIA["62x100"], high_resolution=True)
    assert len(pages) == 2
    for page in pages:
        assert (page.width(), page.height()) == (2218, 696)
        assert page.text("qllabel_orientation") == "landscape"

    rows = shipping_label_pages(make_label(), Settings(high_resolution=True), MEDIA["62x100"])
    assert len(rows) == 2
    for page in rows:
        assert len(page) == 2 * MEDIA["62x100"].printable_h
        assert all(len(row) == ROW_BYTES for row in page)


def test_pages_are_printer_ready(qapp):
    settings = Settings(mirror_design=False)
    pages = shipping_label_pages(make_label(), settings, MEDIA["62x100"])
    assert len(pages) == 2
    for page in pages:
        assert len(page) == MEDIA["62x100"].printable_h
        assert all(len(row) == ROW_BYTES for row in page)
        assert any(any(row) for row in page)


def test_copies_repeat_the_whole_set(qapp):
    pages = shipping_label_pages(make_label(), Settings(), MEDIA["62x100"], copies=2)
    assert len(pages) == 4


def test_safe_split_does_not_cut_a_barcode(qapp):
    img = QImage(1200, 1800, QImage.Format.Format_ARGB32)
    img.fill(QColor(255, 255, 255))
    p = QPainter(img)
    # A bar/band crossing the exact middle, like a barcode across the join.
    p.fillRect(QRectF(0, 880, 1200, 40), QColor(0, 0, 0))
    p.end()

    safe = split_shipping_label(img, MEDIA["62x100"], safe_split=True)
    inks = [ink(page) for page in safe]
    assert min(inks) == 0 and max(inks) > 1000     # whole band on one label

    halves = split_shipping_label(img, MEDIA["62x100"], safe_split=False)
    assert all(ink(page) > 0 for page in halves)   # forced split cuts it


def test_far_away_whitespace_does_not_shrink_the_label(qapp):
    img = QImage(1200, 1800, QImage.Format.Format_ARGB32)
    img.fill(QColor(255, 255, 255))
    p = QPainter(img)
    p.fillRect(QRectF(0, 540, 1200, 720), QColor(0, 0, 0))
    p.fillRect(QRectF(0, 1098, 1200, 18), QColor(255, 255, 255))   # gap at ~61%
    p.end()

    safe = split_shipping_label(img, MEDIA["62x100"], safe_split=True)
    exact = split_shipping_label(img, MEDIA["62x100"], safe_split=False)
    # The safe split would cost too much scale, so it falls back to 50/50.
    for a, b in zip(safe, exact):
        assert qimage_to_gray(a).tobytes() == qimage_to_gray(b).tobytes()


def test_overlap_is_accepted(qapp):
    pages = split_shipping_label(make_label(), MEDIA["62x100"], overlap_mm=3)
    assert len(pages) == 2
    assert all(ink(page) > 1000 for page in pages)


def test_loads_first_page_of_pdf(qapp, tmp_path):
    path = tmp_path / "label.pdf"
    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QSizeF(4, 6), QPageSize.Unit.Inch))
    writer.setResolution(300)
    p = QPainter(writer)
    p.fillRect(QRectF(0, 0, writer.width(), writer.height()), QColor(255, 255, 255))
    p.fillRect(QRectF(0, 0, writer.width(), writer.height() * 0.1), QColor(0, 0, 0))
    p.end()

    img = load_shipping_label(path)
    assert abs(img.width() / img.height() - 4 / 6) < 0.02
    assert len(split_shipping_label(path)) == 2


def test_preview_files_and_end_to_end_print(qapp, tmp_path):
    img = make_label()
    paths = save_shipping_preview(img, tmp_path / "part")
    assert [p.name for p in paths] == ["part-1.png", "part-2.png"]
    assert all(p.exists() for p in paths)

    from test_printer import FakeTransport
    ft = FakeTransport(completions=2)
    res = print_shipping_label(img, Settings(), MEDIA["62x100"], factory=lambda s: ft)
    assert (res.pages_sent, res.pages_confirmed) == (2, 2)
    assert bytes(ft.written).count(b"\x1b\x69\x7a") == 2


def test_missing_file_is_a_clear_error():
    try:
        load_shipping_label("/definitely/not/a/label.pdf")
    except ShippingLabelError as e:
        assert "not found" in str(e)
    else:
        raise AssertionError("expected ShippingLabelError")
