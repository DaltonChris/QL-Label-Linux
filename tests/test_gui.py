from qllabel.gui.main_window import MainWindow
from qllabel.items import LabelItem
from qllabel.settings import Settings


def make(qapp, tmp_path):
    return MainWindow(settings=Settings())


def test_add_edit_undo_redo(qapp, tmp_path):
    w = make(qapp, tmp_path)
    assert len(w.scene.label_items()) == 0
    t = w.add_item("text")
    w.add_item("qr")
    assert len(w.scene.label_items()) == 2
    w.undo()
    assert len(w.scene.label_items()) == 1
    w.redo()
    assert len(w.scene.label_items()) == 2
    w.scene.clearSelection()
    w.scene.label_items()[0].setSelected(True)
    assert w.panel.item is not None and w.panel._geo


def test_property_edit_and_save_load(qapp, tmp_path):
    w = make(qapp, tmp_path)
    it = w.add_item("text")
    w.panel.item = it
    w.panel._set("text", "Edited")
    w.panel._geometry_edited("w", 50.0)
    assert it.raw["text"] == "Edited" and abs(it.w - 591) < 2
    path = str(tmp_path / "a.qllabel")
    w.path = path
    assert w.save()
    w2 = make(qapp, tmp_path)
    w2.open_path(path)
    items = w2.scene.label_items()
    assert len(items) == 1 and items[0].raw["text"] == "Edited"


def test_resize_keeps_corner_when_rotated(qapp, tmp_path):
    w = make(qapp, tmp_path)
    it = w.add_item("shape")
    it.setRotation(37)
    before = it.mapToScene(0, 0)
    it.set_size(it.w + 120, it.h + 40)
    after = it.mapToScene(0, 0)
    assert abs(before.x() - after.x()) < 0.01 and abs(before.y() - after.y()) < 0.01


def test_orientation_switch(qapp, tmp_path):
    w = make(qapp, tmp_path)
    w.orient_combo.setCurrentIndex(1)
    assert w.orientation == "portrait" and w.scene.page.width() == 696
    assert w.current_doc().canvas_size() == (696, 1109)


def test_duplicate_delete_center(qapp, tmp_path):
    w = make(qapp, tmp_path)
    it = w.add_item("barcode")
    w.duplicate()
    assert len(w.scene.label_items()) == 2
    w._center(True)
    w.delete_selected()
    assert len(w.scene.label_items()) == 1


def test_snap_grid_is_0_2_mm(qapp, tmp_path):
    from qllabel.items import SNAP, SNAP_MM
    assert abs(SNAP_MM - 0.2) < 1e-9
    w = make(qapp, tmp_path)
    it = w.add_item("shape")
    it.setPos(37, 83)
    assert abs(it.pos().x() / SNAP - round(it.pos().x() / SNAP)) < 1e-6
    assert abs(it.pos().y() / SNAP - round(it.pos().y() / SNAP)) < 1e-6


def test_grab_window(qapp, tmp_path):
    w = make(qapp, tmp_path)
    from qllabel.render import calibration_doc
    w.load_doc(calibration_doc())
    w.show()
    qapp.processEvents()
    pm = w.grab()
    assert pm.width() > 400
    pm.save("/tmp/gui_grab.png")
