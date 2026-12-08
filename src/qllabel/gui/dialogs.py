"""Print, settings, shipping and about dialogs."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)

from ..model import Document
from ..render import bits_to_qimage, qimage_to_gray, render_document
from ..settings import Settings
from . import icons, theme


def read_csv_rows(path: str) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        return [dict(r) for r in csv.DictReader(f, dialect=dialect)]


# --------------------------------------------------------------------------- helpers
def _label(text: str, object_name: str = "") -> QLabel:
    label = QLabel(text)
    if object_name:
        label.setObjectName(object_name)
    return label


def _section(text: str) -> QLabel:
    return _label(text, "sectionLabel")


def _icon_tile(icon_name: str, size: int = 44, icon_size: int = 22,
               color: Optional[str] = None) -> QFrame:
    tile = QFrame()
    tile.setObjectName("iconTile")
    tile.setFixedSize(size, size)
    lay = QVBoxLayout(tile)
    lay.setContentsMargins(0, 0, 0, 0)
    pic = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
    pic.setPixmap(icons.icon(icon_name, color or theme.COLORS["accent"], icon_size).pixmap(icon_size, icon_size))
    lay.addWidget(pic)
    return tile


def _header(icon_name: str, title: str, subtitle: str) -> QWidget:
    host = QWidget()
    lay = QHBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(13)
    lay.addWidget(_icon_tile(icon_name, 46, 23))
    text = QVBoxLayout()
    text.setSpacing(2)
    heading = _label(title, "dialogTitle")
    sub = _label(subtitle, "muted")
    sub.setWordWrap(True)
    text.addWidget(heading)
    text.addWidget(sub)
    lay.addLayout(text, 1)
    return host


def _card(margins=(16, 14, 16, 14), spacing: int = 10) -> tuple[QFrame, QVBoxLayout]:
    card = QFrame()
    card.setObjectName("card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return card, lay


def _check(text: str, checked: bool, tip: Optional[str] = None) -> QCheckBox:
    box = QCheckBox(text)
    box.setChecked(checked)
    if tip:
        box.setToolTip(tip)
    return box


def _field_row(label_text: str, widget: QWidget) -> QWidget:
    host = QWidget()
    lay = QHBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(10)
    lab = _label(label_text, "fieldLabel")
    lab.setMinimumWidth(170)
    lay.addWidget(lab)
    lay.addWidget(widget, 1)
    return host


# --------------------------------------------------------------------------- print
class PrintDialog(QDialog):
    def __init__(self, parent, doc: Document, settings: Settings):
        super().__init__(parent)
        self.setWindowTitle("Print label — qllabel")
        self.setMinimumSize(820, 650)
        self.resize(860, 670)
        self.doc, self.settings = doc, settings
        self.rows: Optional[List[Dict[str, str]]] = None
        self._preview_pixmap: Optional[QPixmap] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 18)
        root.setSpacing(16)
        root.addWidget(_header("printer", "Print label",
                               "A 1-bit preview of exactly what the printer will receive."))

        body = QHBoxLayout()
        body.setSpacing(16)

        preview_card, preview_lay = _card((16, 14, 16, 14))
        preview_card.setObjectName("softCard")
        preview_lay.addWidget(_section("OUTPUT PREVIEW"))
        self.preview = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(400, 340)
        self.preview.setStyleSheet("background:#ffffff; border:1px solid #d6e0ec; border-radius:8px;")
        preview_lay.addWidget(self.preview, 1)
        self.caption = _label("62 x 100 mm  ·  300 dpi  ·  1-bit", "muted")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_lay.addWidget(self.caption)
        body.addWidget(preview_card, 1)

        controls = QWidget()
        controls.setFixedWidth(310)
        controls_lay = QVBoxLayout(controls)
        controls_lay.setContentsMargins(0, 0, 0, 0)
        controls_lay.setSpacing(12)

        settings_card, settings_lay = _card()
        settings_lay.addWidget(_section("PRINT SETTINGS"))
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(10)
        self.copies = QSpinBox()
        self.copies.setRange(1, 500)
        self.copies.setValue(1)
        form.addRow(_label("Copies", "fieldLabel"), self.copies)
        self.cut = _check("Cut after each label", settings.auto_cut)
        form.addRow("", self.cut)
        settings_lay.addLayout(form)
        controls_lay.addWidget(settings_card)

        batch_card, batch_lay = _card()
        batch_lay.addWidget(_section("BATCH DATA"))
        batch_hint = _label("Optional CSV with a header row for {{field}} placeholders.", "muted")
        batch_hint.setWordWrap(True)
        batch_hint.setStyleSheet("font-size:10px;")
        batch_lay.addWidget(batch_hint)
        batch_row = QHBoxLayout()
        batch_row.setSpacing(6)
        self.csv_edit = QLineEdit()
        self.csv_edit.setReadOnly(True)
        self.csv_edit.setPlaceholderText("No CSV selected")
        batch_row.addWidget(self.csv_edit, 1)
        pick = QPushButton("Choose…")
        pick.setProperty("role", "subtle")
        batch_row.addWidget(pick)
        clear = QPushButton()
        clear.setIcon(icons.icon("x", theme.COLORS["muted"], 14))
        clear.setToolTip("Clear the CSV")
        clear.setFixedSize(30, 30)
        clear.setProperty("role", "ghost")
        batch_row.addWidget(clear)
        batch_lay.addLayout(batch_row)
        self.batch_status = _label("No CSV loaded — every copy prints the same design.", "muted")
        self.batch_status.setWordWrap(True)
        self.batch_status.setStyleSheet("font-size:10px;")
        batch_lay.addWidget(self.batch_status)
        controls_lay.addWidget(batch_card)

        summary_card, summary_lay = _card((16, 14, 16, 14))
        summary_card.setObjectName("summaryCard")
        summary_row = QHBoxLayout()
        summary_row.setSpacing(8)
        self.count_label = _label("1")
        self.count_label.setStyleSheet("font-size:30px; font-weight:700; color:#1d4ed8;")
        summary_row.addWidget(self.count_label, 0, Qt.AlignmentFlag.AlignBottom)
        self.count_caption = _label("label will print")
        self.count_caption.setStyleSheet("color:#1e40af; font-weight:600; padding-bottom:6px;")
        summary_row.addWidget(self.count_caption, 1, Qt.AlignmentFlag.AlignBottom)
        summary_lay.addLayout(summary_row)
        self.info = _label("", "muted")
        self.info.setWordWrap(True)
        self.info.setStyleSheet("font-size:10px;")
        summary_lay.addWidget(self.info)
        controls_lay.addWidget(summary_card)
        controls_lay.addStretch(1)
        body.addWidget(controls)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        tip = _label("Everything is generated locally — nothing is uploaded.", "muted")
        tip.setStyleSheet("font-size:10px;")
        footer.addWidget(tip)
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("role", "ghost")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.print_btn = QPushButton("Print 1 label")
        self.print_btn.setProperty("role", "primary")
        self.print_btn.setIcon(icons.icon("printer", "#ffffff", 16))
        self.print_btn.clicked.connect(self.accept)
        footer.addWidget(self.print_btn)
        root.addLayout(footer)

        pick.clicked.connect(self._pick_csv)
        clear.clicked.connect(self._clear_csv)
        self.copies.valueChanged.connect(self._update_info)
        self._refresh_preview()

    # ---- batch handling ------------------------------------------------
    def load_csv(self, path: str, quiet: bool = False) -> bool:
        try:
            rows = read_csv_rows(path)
        except Exception as e:
            self.rows = None
            self.csv_edit.clear()
            self.batch_status.setText(f"Could not read CSV: {e}")
            self.batch_status.setStyleSheet("font-size:10px; color:#b91c1c;")
            self._refresh_preview()
            return False
        if not rows:
            self.rows = None
            self.csv_edit.clear()
            self.batch_status.setText("The CSV has no data rows.")
            self.batch_status.setStyleSheet("font-size:10px; color:#b91c1c;")
            self._refresh_preview()
            return False
        self.rows = rows
        self.csv_edit.setText(Path(path).name)
        self.csv_edit.setToolTip(path)
        fields = ", ".join(list(rows[0].keys())[:6])
        self.batch_status.setText(f"{len(rows)} row(s) ready — fields: {fields}")
        self.batch_status.setStyleSheet("font-size:10px; color:#15803d;")
        self._refresh_preview()
        return True

    def _pick_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose CSV", "",
                                              "CSV files (*.csv *.txt *.tsv);;All files (*)")
        if path:
            self.load_csv(path)

    def _clear_csv(self) -> None:
        self.rows = None
        self.csv_edit.clear()
        self.csv_edit.setToolTip("")
        self.batch_status.setText("No CSV loaded — every copy prints the same design.")
        self.batch_status.setStyleSheet("font-size:10px;")
        self._refresh_preview()

    # ---- preview -------------------------------------------------------
    def _refresh_preview(self) -> None:
        row = self.rows[0] if self.rows is not None else {}
        img = render_document(self.doc, row, 1)
        bits = qimage_to_gray(img) < self.settings.threshold      # 1-bit, in design orientation
        self._preview_pixmap = QPixmap.fromImage(bits_to_qimage(bits))
        self._apply_preview()
        self._update_info()

    def _apply_preview(self) -> None:
        if self._preview_pixmap is None or self.preview.width() < 20:
            return
        target = self.preview.size() * 0.9
        self.preview.setPixmap(self._preview_pixmap.scaled(
            target, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._apply_preview()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self.print_btn.setFocus()
        self._apply_preview()

    def _update_info(self) -> None:
        n = (len(self.rows) if self.rows is not None else 1) * self.copies.value()
        if self.rows:
            src = f"From {len(self.rows)} CSV row(s), one label per row, times {self.copies.value()} copy/copies."
        else:
            src = f"{self.copies.value()} copy/copies of the current design."
        self.info.setText(src)
        self.count_label.setText(str(n))
        self.count_caption.setText("labels will print" if n != 1 else "label will print")
        self.print_btn.setText(f"Print {n} label{'s' if n != 1 else ''}")


# --------------------------------------------------------------------------- settings
class SettingsDialog(QDialog):
    def __init__(self, parent, s: Settings):
        super().__init__(parent)
        self.setWindowTitle("Printer settings — qllabel")
        self.setMinimumSize(650, 780)
        self.resize(680, 830)
        self.s = s

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 18)
        root.setSpacing(14)
        root.addWidget(_header("settings", "Printer settings",
                               "Connection, output behaviour and calibration for the QL-700."))

        connection = QGroupBox("CONNECTION")
        conn_form = QFormLayout(connection)
        conn_form.setContentsMargins(14, 20, 14, 12)
        conn_form.setVerticalSpacing(10)
        self.backend = QComboBox()
        self.backend.addItem("USB direct via libusb — recommended", "usb")
        self.backend.addItem("Kernel device file (/dev/usb/lpN)", "file")
        self.backend.setCurrentIndex(0 if s.backend == "usb" else 1)
        conn_form.addRow(_label("Connection", "fieldLabel"), self.backend)
        self.path = QLineEdit(s.device_path)
        conn_form.addRow(_label("Device file", "fieldLabel"), self.path)
        conn_hint = _label("The device file is only used with the kernel backend.", "muted")
        conn_hint.setStyleSheet("font-size:10px;")
        conn_form.addRow("", conn_hint)
        root.addWidget(connection)

        output = QGroupBox("OUTPUT")
        output_lay = QVBoxLayout(output)
        output_lay.setContentsMargins(14, 20, 14, 12)
        output_lay.setSpacing(8)
        self.cut = _check("Cut after each label", s.auto_cut)
        self.check = _check("Verify the loaded roll matches the label", s.check_media,
                            "Refuses to print if the roll is not 62 x 100 mm die-cut.")
        self.compress = _check("Compress raster data", s.use_compression,
                               "Newer QL models only — the QL-700 does not support this.")
        for box in (self.cut, self.check, self.compress):
            output_lay.addWidget(box)
        root.addWidget(output)

        calibration = QGroupBox("CALIBRATION && QUALITY")
        cal_lay = QVBoxLayout(calibration)
        cal_lay.setContentsMargins(14, 20, 14, 12)
        cal_lay.setSpacing(8)
        self.hires = _check("High resolution: 600 dpi along the feed (experimental)", s.high_resolution,
                            "Some QL-700 firmware prints this mode at half length. Leave it off unless tested.")
        self.rot = _check("Rotate output 180 degrees", s.rotate_180,
                          "Use this if the calibration label prints upside-down.")
        self.mirror = _check("Mirror design left-right (needed on the QL-700)", s.mirror_design)
        for box in (self.hires, self.rot, self.mirror):
            cal_lay.addWidget(box)

        threshold_title = _label("Black threshold", "fieldLabel")
        cal_lay.addWidget(threshold_title)
        threshold_row = QHBoxLayout()
        threshold_row.setSpacing(10)
        self.thr = QSpinBox()
        self.thr.setRange(30, 230)
        self.thr.setValue(s.threshold)
        self.thr.setFixedWidth(74)
        self.thr_slider = QSlider(Qt.Orientation.Horizontal)
        self.thr_slider.setRange(30, 230)
        self.thr_slider.setValue(s.threshold)
        self.thr_slider.valueChanged.connect(self.thr.setValue)
        self.thr.valueChanged.connect(self.thr_slider.setValue)
        threshold_row.addWidget(self.thr_slider, 1)
        threshold_row.addWidget(self.thr)
        cal_lay.addLayout(threshold_row)
        threshold_hint = _label("Lower values keep more light greys; raise it if text looks too heavy.", "muted")
        threshold_hint.setStyleSheet("font-size:10px;")
        cal_lay.addWidget(threshold_hint)
        root.addWidget(calibration)

        info, info_lay = _card((14, 12, 14, 12), 8)
        info.setObjectName("infoCard")
        info_row = QHBoxLayout()
        info_row.setSpacing(9)
        info_icon = QLabel()
        info_icon.setPixmap(icons.icon("info", theme.COLORS["accent"], 16).pixmap(16, 16))
        info_icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        info_row.addWidget(info_icon)
        hint = _label("First time? Print a calibration label from Printer > Print calibration label. "
                      "If it is upside-down tick Rotate 180; if text is mirrored tick Mirror design.",
                      "muted")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#1e40af; font-size:10px;")
        info_row.addWidget(hint, 1)
        info_lay.addLayout(info_row)
        root.addWidget(info)
        root.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("role", "ghost")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        save = QPushButton("Save settings")
        save.setProperty("role", "primary")
        save.clicked.connect(self.accept)
        footer.addWidget(save)
        root.addLayout(footer)

    def apply(self) -> Settings:
        s = self.s
        s.backend = self.backend.currentData()
        s.device_path = self.path.text().strip() or "/dev/usb/lp0"
        s.auto_cut, s.check_media = self.cut.isChecked(), self.check.isChecked()
        s.use_compression = self.compress.isChecked()
        s.high_resolution = self.hires.isChecked()
        s.rotate_180, s.mirror_design, s.threshold = self.rot.isChecked(), self.mirror.isChecked(), self.thr.value()
        return s


# --------------------------------------------------------------------------- about
class AboutDialog(QDialog):
    def __init__(self, parent, version: str):
        super().__init__(parent)
        self.setWindowTitle("About qllabel")
        self.setFixedWidth(560)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 26, 28, 22)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)
        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(64).scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo)
        text = QVBoxLayout()
        text.setSpacing(2)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        title = QLabel("qllabel")
        title.setStyleSheet("font-size:26px; font-weight:700;")
        name_row.addWidget(title)
        pill = QLabel(f"v{version}")
        pill.setObjectName("kindPill")
        name_row.addWidget(pill)
        name_row.addStretch(1)
        text.addLayout(name_row)
        tagline = _label("A native Linux label studio for Brother QL printers.", "muted")
        text.addWidget(tagline)
        header.addLayout(text, 1)
        root.addLayout(header)

        features, features_lay = _card((16, 14, 16, 14), 9)
        features_lay.addWidget(_section("WHAT MAKES IT DIFFERENT"))
        for icon_name, title_text, body in (
            ("usb", "Direct USB raster printing", "No CUPS queue, no driver install, no Wine layer."),
            ("monitor", "Native Qt application", "Runs on Linux the way a desktop app should."),
            ("shield", "Offline and MIT licensed", "Your labels never leave the machine."),
        ):
            row = QHBoxLayout()
            row.setSpacing(10)
            pic = QLabel()
            pic.setPixmap(icons.icon(icon_name, theme.COLORS["accent"], 17).pixmap(17, 17))
            pic.setAlignment(Qt.AlignmentFlag.AlignTop)
            row.addWidget(pic)
            col = QVBoxLayout()
            col.setSpacing(0)
            t = QLabel(title_text)
            t.setStyleSheet("font-weight:600; font-size:11px;")
            b = _label(body, "muted")
            b.setStyleSheet("font-size:10px;")
            b.setWordWrap(True)
            col.addWidget(t)
            col.addWidget(b)
            row.addLayout(col, 1)
            features_lay.addLayout(row)
        root.addWidget(features)

        legal = _label("Not affiliated with or endorsed by Brother Industries. “Brother”, “P-touch” and "
                       "“QL-700” are trademarks of their owner. Printing uses Brother's published raster "
                       "command protocol.", "muted")
        legal.setWordWrap(True)
        legal.setStyleSheet("font-size:9px; color:#94a3b8;")
        root.addWidget(legal)

        footer = QHBoxLayout()
        footer.addStretch(1)
        close = QPushButton("Close")
        close.setProperty("role", "primary")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        root.addLayout(footer)


# --------------------------------------------------------------------------- shipping
class ShippingDialog(QDialog):
    def __init__(self, parent, settings: Settings):
        super().__init__(parent)
        self.setWindowTitle("Print 4 x 6 shipping label — qllabel")
        self.setMinimumSize(820, 680)
        self.resize(860, 700)
        self.settings = settings
        self.path: Optional[str] = None
        self._previews: List[QPixmap] = []
        self._reset_timer = QTimer(self, singleShot=True, interval=220)
        self._reset_timer.timeout.connect(self._load_previews)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 18)
        root.setSpacing(14)
        root.addWidget(_header("split", "Print a 4 x 6 shipping label",
                               "Split a carrier label across two 62 x 100 mm labels."))

        info, info_lay = _card((14, 12, 14, 12), 8)
        info.setObjectName("infoCard")
        info_row = QHBoxLayout()
        info_row.setSpacing(9)
        info_icon = QLabel()
        info_icon.setPixmap(icons.icon("info", theme.COLORS["accent"], 16).pixmap(16, 16))
        info_icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        info_row.addWidget(info_icon)
        explanation = _label("Choose a PDF, PNG or JPG of the carrier label. qllabel scales it, "
                             "splits it into two halves and prints them in order. The join is moved "
                             "to a blank band where possible so barcodes and text stay intact.",
                             "muted")
        explanation.setWordWrap(True)
        explanation.setStyleSheet("color:#1e40af; font-size:10px;")
        info_row.addWidget(explanation, 1)
        info_lay.addLayout(info_row)
        root.addWidget(info)

        choose_row = QHBoxLayout()
        choose_row.setSpacing(8)
        self.path_edit = QLineEdit()
        self.path_edit.setReadOnly(True)
        self.path_edit.setPlaceholderText("No shipping label selected")
        choose_row.addWidget(self.path_edit, 1)
        browse = QPushButton("Choose PDF or image…")
        browse.setIcon(icons.icon("folder", theme.COLORS["text_soft"], 16))
        browse.clicked.connect(self._browse)
        choose_row.addWidget(browse)
        root.addLayout(choose_row)

        preview_row = QHBoxLayout()
        preview_row.setSpacing(12)
        self.preview_labels: List[QLabel] = []
        for index, caption in enumerate(("Label 1 — first half", "Label 2 — second half")):
            card, card_lay = _card((12, 12, 12, 12), 8)
            card.setObjectName("softCard")
            header_row = QHBoxLayout()
            header_row.setSpacing(6)
            number = QLabel(str(index + 1))
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setFixedSize(20, 20)
            number.setStyleSheet("background:#dbeafe; color:#1d4ed8; border-radius:10px; "
                                 "font-size:10px; font-weight:700;")
            header_row.addWidget(number)
            caption_label = _label(caption, "muted")
            caption_label.setStyleSheet("font-size:10px;")
            header_row.addWidget(caption_label, 1)
            card_lay.addLayout(header_row)
            preview = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            preview.setMinimumSize(330, 220)
            preview.setStyleSheet("background:#ffffff; border:1px solid #d6e0ec; border-radius:8px;")
            card_lay.addWidget(preview, 1)
            self.preview_labels.append(preview)
            preview_row.addWidget(card, 1)
        root.addLayout(preview_row, 1)

        options, options_lay = _card((14, 12, 14, 12), 8)
        options_lay.addWidget(_section("OPTIONS"))
        options_row = QHBoxLayout()
        options_row.setSpacing(18)
        overlap_label = _label("Overlap at the join", "fieldLabel")
        options_row.addWidget(overlap_label)
        self.overlap = QDoubleSpinBox()
        self.overlap.setRange(0.0, 10.0)
        self.overlap.setSingleStep(0.5)
        self.overlap.setDecimals(1)
        self.overlap.setSuffix(" mm")
        self.overlap.setFixedWidth(88)
        self.overlap.valueChanged.connect(self._schedule_preview)
        options_row.addWidget(self.overlap)
        self.safe = _check("Move the join to a blank area", True,
                           "Avoids cutting barcodes or text in half.")
        self.safe.toggled.connect(self._schedule_preview)
        options_row.addWidget(self.safe)
        options_row.addStretch(1)
        copies_label = _label("Copies", "fieldLabel")
        options_row.addWidget(copies_label)
        self.copies = QSpinBox()
        self.copies.setRange(1, 20)
        self.copies.setValue(1)
        self.copies.setFixedWidth(64)
        self.copies.valueChanged.connect(self._update_count)
        options_row.addWidget(self.copies)
        options_lay.addLayout(options_row)
        root.addWidget(options)

        self.error = _label("", "muted")
        self.error.setWordWrap(True)
        self.error.setStyleSheet("font-size:10px; color:#b91c1c;")
        root.addWidget(self.error)

        footer = QHBoxLayout()
        self.status = _label("Choose a shipping label to preview the two halves.", "muted")
        self.status.setStyleSheet("font-size:10px;")
        footer.addWidget(self.status, 1)
        cancel = QPushButton("Cancel")
        cancel.setProperty("role", "ghost")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.print_btn = QPushButton("Print 2 labels")
        self.print_btn.setProperty("role", "primary")
        self.print_btn.setIcon(icons.icon("printer", "#ffffff", 16))
        self.print_btn.setEnabled(False)
        self.print_btn.clicked.connect(self.accept)
        footer.addWidget(self.print_btn)
        root.addLayout(footer)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose 4 x 6 shipping label", "",
            "Shipping labels (*.pdf *.png *.jpg *.jpeg *.bmp *.gif *.webp);;All files (*)")
        if path:
            self.set_path(path)

    def set_path(self, path: str) -> None:
        self.path = path
        self.path_edit.setText(Path(path).name)
        self.path_edit.setToolTip(path)
        self._load_previews()

    def _schedule_preview(self) -> None:
        if self.path:
            self._reset_timer.start()

    def _load_previews(self) -> None:
        if not self.path:
            return
        from ..shipping import ShippingLabelError, split_shipping_label
        self.error.clear()
        try:
            pages = split_shipping_label(self.path, "62x100", overlap_mm=self.overlap.value(),
                                         safe_split=self.safe.isChecked())
        except (ShippingLabelError, OSError, ValueError) as e:
            self._previews = []
            for label in self.preview_labels:
                label.clear()
            self.print_btn.setEnabled(False)
            self.error.setText(str(e))
            self.status.setText("Could not read the shipping label.")
            return
        self._previews = [QPixmap.fromImage(img) for img in pages]
        self.print_btn.setEnabled(True)
        self._update_count()
        self.status.setText("Ready — the two halves are printed in order, first half first.")
        self._apply_previews()

    def _update_count(self) -> None:
        count = len(self._previews) * self.copies.value()
        self.print_btn.setText(f"Print {count} label{'s' if count != 1 else ''}")

    def _apply_previews(self) -> None:
        for label, pixmap in zip(self.preview_labels, self._previews):
            if pixmap.isNull() or label.width() < 20:
                continue
            label.setPixmap(pixmap.scaled(label.size() * 0.94, Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._apply_previews()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._apply_previews()
