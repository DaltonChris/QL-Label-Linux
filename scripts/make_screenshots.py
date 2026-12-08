#!/usr/bin/env python3
"""Render the screenshots used by the qllabel showcase page.

The script is intentionally headless: it uses Qt's offscreen platform so it can
run in CI or over SSH, and captures at 2x for crisp images on HiDPI screens.

    python scripts/make_screenshots.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "2")
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from qllabel.gui import theme  # noqa: E402
from qllabel.gui.dialogs import AboutDialog, PrintDialog, SettingsDialog, ShippingDialog  # noqa: E402
from qllabel.gui.main_window import MainWindow  # noqa: E402
from qllabel.model import Document  # noqa: E402
from qllabel.render import calibration_doc  # noqa: E402
from qllabel.settings import Settings  # noqa: E402

OUT = ROOT / "site" / "images"
EXAMPLES = ROOT / "examples"


def pump(times: int = 8) -> None:
    for _ in range(times):
        QApplication.processEvents()


def save(widget, name: str) -> None:
    pump()
    pixmap = widget.grab()
    path = OUT / name
    pixmap.save(str(path), "PNG")
    print(f"{path.relative_to(ROOT)}  {pixmap.width()}x{pixmap.height()}", flush=True)


def select(win: MainWindow, kind: str, text: str | None = None) -> None:
    win.scene.clearSelection()
    for item in win.scene.label_items():
        if item.kind != kind:
            continue
        if text is not None and text not in str(item.raw.get("text", "")):
            continue
        item.setSelected(True)
        return


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setApplicationName("qllabel")
    theme.install(app)
    settings = Settings()

    # 1. The designer, with a real design and the inspector populated.
    win = MainWindow(path=str(EXAMPLES / "demo-label.qllabel"))
    win.show()
    pump()
    select(win, "barcode")
    win.set_printer_state("ready", "QL-700 · ready")
    win.status_hint.setText("Ready · 9 objects")
    pump()
    save(win, "01-designer.png")

    # 2. Text formatting: scroll the inspector to the type controls.
    select(win, "text", "AURORA BLEND")
    pump()
    bar = win.panel_scroll.verticalScrollBar()
    bar.setValue(min(190, bar.maximum()))
    pump()
    save(win, "02-text-inspector.png")
    bar.setValue(0)

    # 3. Print dialog with a CSV batch loaded.
    doc = Document.load(str(EXAMPLES / "shipping.qllabel"))
    print_dlg = PrintDialog(win, doc, settings)
    print_dlg.load_csv(str(EXAMPLES / "addresses.csv"))
    print_dlg.show()
    pump()
    save(print_dlg, "03-batch-print.png")
    print_dlg.close()

    # 4. Printer settings.
    settings_dlg = SettingsDialog(win, settings)
    settings_dlg.show()
    pump()
    save(settings_dlg, "04-printer-settings.png")
    settings_dlg.close()

    # 5. Splitting a 4 x 6 shipping label over two labels.
    shipping_dlg = ShippingDialog(win, settings)
    shipping_dlg.set_path(str(EXAMPLES / "demo-shipping-label.png"))
    shipping_dlg.show()
    pump(12)
    save(shipping_dlg, "05-shipping-split.png")
    shipping_dlg.close()

    # 6. Calibration label in the editor.
    cal = MainWindow(settings=Settings())
    cal.load_doc(calibration_doc())
    cal._reset_history()
    cal.show()
    cal.set_printer_state("ready", "QL-700 · ready")
    cal.status_hint.setText("Calibration label · 62 x 100 mm")
    pump(12)
    save(cal, "06-calibration.png")

    # 7. About window.
    about = AboutDialog(win, "0.2.4")
    about.show()
    pump()
    save(about, "07-about.png")
    about.close()


if __name__ == "__main__":
    main()
