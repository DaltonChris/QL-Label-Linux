import numpy as np

from qllabel.media import HEAD_PINS, MEDIA, ROW_BYTES
from qllabel.model import Document, substitute
from qllabel.render import bits_to_rows, render_document, render_rows, calibration_doc, to_print_bits
from qllabel.settings import Settings


def text_doc(orientation="landscape", **props):
    p = dict(text="Hello", size=48.0)
    p.update(props)
    return Document(orientation=orientation, items=[
        {"type": "text", "x": 100, "y": 100, "w": 500, "h": 200, "rotation": 0, "props": p}])


def test_canvas_sizes():
    assert Document().canvas_size() == (1109, 696)
    assert Document(orientation="portrait").canvas_size() == (696, 1109)


def test_rows_geometry(qapp):
    for orient in ("landscape", "portrait"):
        rows = render_rows(text_doc(orient), Settings())
        assert len(rows) == 1109 and all(len(r) == ROW_BYTES for r in rows)
        assert any(any(r) for r in rows)


def test_high_resolution_rows(qapp):
    s = Settings(high_resolution=True)
    for orient in ("landscape", "portrait"):
        rows = render_rows(text_doc(orient), s)
        assert len(rows) == 2 * 1109 and all(len(r) == ROW_BYTES for r in rows)
        assert any(any(r) for r in rows)


def test_margins_stay_blank(qapp):
    # 12 head pins on each side of the 696 printable dots must never be inked
    rows = render_rows(calibration_doc(), Settings())
    arr = np.unpackbits(np.frombuffer(b"".join(rows), dtype=np.uint8).reshape(-1, ROW_BYTES), axis=1)
    assert arr.shape == (1109, HEAD_PINS)
    assert arr[:, :12].sum() == 0 and arr[:, -12:].sum() == 0
    assert arr[:, 12:-12].sum() > 1000


def test_orientation_transforms(qapp):
    doc = text_doc()
    img = render_document(doc)
    base = to_print_bits(img, doc, Settings(mirror_design=False))
    rot = to_print_bits(img, doc, Settings(mirror_design=False, rotate_180=True))
    mir = to_print_bits(img, doc, Settings(mirror_design=True))
    assert np.array_equal(rot, base[::-1, ::-1])
    # Mirroring the design before the landscape rotation flips the printed strip top-to-bottom.
    assert np.array_equal(mir, base[::-1, :])
    # landscape design is rotated clockwise: design top-left text lands at the top-RIGHT of the strip
    assert base[:, 348:].sum() > base[:, :348].sum()


def test_portrait_is_not_rotated(qapp):
    doc = text_doc("portrait")
    bits = to_print_bits(render_document(doc), doc, Settings())
    assert bits[:400, :].sum() > 0 and bits[700:, :].sum() == 0


def test_all_item_kinds_render(qapp):
    doc = Document(items=[
        {"type": "qr", "x": 10, "y": 10, "w": 250, "h": 250, "rotation": 0, "props": {"data": "hello", "ec": "H"}},
        {"type": "barcode", "x": 300, "y": 10, "w": 500, "h": 150, "rotation": 0,
         "props": {"data": "590123412345", "symbology": "ean13", "show_text": True}},
        {"type": "barcode", "x": 300, "y": 200, "w": 500, "h": 150, "rotation": 0,
         "props": {"data": "ABC-123", "symbology": "code39", "show_text": False}},
        {"type": "shape", "x": 10, "y": 400, "w": 200, "h": 100, "rotation": 30,
         "props": {"shape": "ellipse", "stroke_mm": 1, "fill": False}},
        {"type": "text", "x": 300, "y": 400, "w": 400, "h": 120, "rotation": 0,
         "props": {"text": "INVERTED", "invert": True, "size": 40}},
    ])
    bits = to_print_bits(render_document(doc), doc, Settings())
    assert bits.sum() > 5000


def test_invalid_barcode_does_not_crash(qapp):
    doc = Document(items=[{"type": "barcode", "x": 0, "y": 0, "w": 500, "h": 150, "rotation": 0,
                           "props": {"data": "abc", "symbology": "ean13"}}])
    assert render_document(doc).width() == 1109


def test_text_fit_shrinks(qapp):
    long = "A very long line of text that cannot possibly fit in one line at this size"
    doc = text_doc(text=long, size=100.0, fit=True)
    bits = to_print_bits(render_document(doc), doc, Settings())
    assert bits.sum() > 0


def test_variable_substitution(qapp):
    assert substitute("Hi {{name}}", None) == "Hi {{name}}"
    assert substitute("Hi {{ name }} #{{n}}", {"name": "Ann"}, 3) == "Hi Ann #3"
    assert substitute("{{missing}}|", {}) == "|"
    d1 = render_document(text_doc(text="{{name}}"), {"name": "Ann"})
    d2 = render_document(text_doc(text="{{name}}"), {"name": "Bob"})
    assert d1 != d2


def test_document_roundtrip(tmp_path):
    d = calibration_doc()
    p = tmp_path / "t.qllabel"
    d.save(p)
    assert Document.load(p).to_dict() == d.to_dict()


def test_document_validation():
    import pytest
    with pytest.raises(ValueError):
        Document.from_dict({"format": "other"})
    with pytest.raises(ValueError):
        Document.from_dict({"format": "qllabel", "media": "nope"})


def test_full_label_encodes_and_decodes(qapp):
    from test_raster import decode_job
    from qllabel.raster import build_job
    doc = calibration_doc()
    rows = render_rows(doc, Settings())
    pages = decode_job(build_job([rows], doc.media_spec))
    assert pages == [rows]
