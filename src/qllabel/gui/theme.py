"""Visual theme for qllabel.

One place for the colour palette, typography and the Qt stylesheet.  Keeping the
theme in a module (rather than a huge inline string) makes it easy to keep the
main window and the dialogs consistent.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

COLORS = {
    "workspace": "#eef2f8",
    "surface": "#ffffff",
    "surface_soft": "#f8fafc",
    "surface_tint": "#f4f8ff",
    "border": "#e2e9f2",
    "border_strong": "#cfdaea",
    "text": "#0f172a",
    "text_soft": "#475569",
    "muted": "#7b8798",
    "accent": "#2563eb",
    "accent_dark": "#1d4ed8",
    "accent_soft": "#eaf2ff",
    "success": "#16a34a",
    "success_soft": "#e9f9ef",
    "warning": "#d97706",
    "warning_soft": "#fff7e8",
    "danger": "#dc2626",
    "danger_soft": "#fef2f2",
    "shadow": "#0f172a",
}


def install(app: QApplication) -> None:
    """Apply the Fusion style, palette, font and stylesheet to an app."""
    app.setStyle("Fusion")
    app.setFont(QFont("Inter", 10))

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(COLORS["workspace"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(COLORS["surface"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(COLORS["surface_soft"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(COLORS["surface"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(COLORS["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["muted"]))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet())


def stylesheet() -> str:
    c = COLORS
    check_icon = (DATA_DIR / "check-white.svg").as_posix()
    return f"""
/* ------------------------------------------------------------------ base */
* {{
    font-family: "Inter", "Noto Sans", "DejaVu Sans", sans-serif;
    outline: none;
}}
QMainWindow, QDialog {{
    background: {c["workspace"]};
    color: {c["text"]};
}}
QWidget {{
    color: {c["text"]};
    font-size: 13px;
}}
QToolTip {{
    background: {c["text"]};
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 6px 9px;
}}

/* --------------------------------------------------------------- menu bar */
QMenuBar {{
    background: {c["surface"]};
    border: none;
    border-bottom: 1px solid {c["border"]};
    padding: 3px 10px;
}}
QMenuBar::item {{
    background: transparent;
    color: {c["text_soft"]};
    padding: 6px 10px;
    border-radius: 6px;
}}
QMenuBar::item:selected {{
    background: {c["accent_soft"]};
    color: {c["accent_dark"]};
}}
QMenu {{
    background: {c["surface"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    background: transparent;
    padding: 7px 30px 7px 10px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {c["accent_soft"]};
    color: {c["accent_dark"]};
}}
QMenu::item:disabled {{ color: #aab5c5; }}
QMenu::separator {{
    height: 1px;
    background: {c["border"]};
    margin: 5px 8px;
}}
QMenu::icon {{ padding-left: 7px; }}

/* ---------------------------------------------------------------- toolbar */
QToolBar#mainToolbar {{
    background: {c["surface"]};
    border: none;
    border-bottom: 1px solid {c["border"]};
    spacing: 5px;
    padding: 8px 12px;
}}
QToolBar#mainToolbar::separator {{
    width: 1px;
    background: {c["border"]};
    margin: 6px 7px;
}}
QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 7px 10px;
    color: {c["text_soft"]};
    font-weight: 500;
}}
QToolButton:hover {{
    background: {c["surface_tint"]};
    border-color: {c["border"]};
    color: {c["text"]};
}}
QToolButton:pressed {{ background: {c["accent_soft"]}; }}
QToolButton:disabled {{ color: #aab5c5; }}
QToolButton[role="primary"] {{
    background: {c["accent"]};
    border-color: {c["accent"]};
    color: #ffffff;
    font-weight: 600;
    padding: 8px 16px;
}}
QToolButton[role="primary"]:hover {{
    background: {c["accent_dark"]};
    border-color: {c["accent_dark"]};
}}
QToolButton[role="primary"]:pressed {{ background: #1e40af; }}
QToolButton[role="primary"]::menu-indicator {{ image: none; width: 0; }}
QToolButton[role="primaryMenu"] {{
    background: {c["accent"]};
    border: 1px solid {c["accent"]};
    border-radius: 8px;
    padding: 3px;
}}
QToolButton[role="primaryMenu"]:hover {{ background: {c["accent_dark"]}; border-color: {c["accent_dark"]}; }}
QToolButton[role="primaryMenu"]::menu-indicator {{ image: none; width: 0; }}
QToolButton[role="subtle"] {{
    background: {c["surface_soft"]};
    border-color: {c["border"]};
    color: {c["text_soft"]};
}}
QToolButton[role="subtle"]:hover {{
    background: {c["accent_soft"]};
    border-color: #c7dcff;
    color: {c["accent_dark"]};
}}
QToolButton[role="danger"]:hover {{
    background: {c["danger_soft"]};
    border-color: #fecaca;
    color: {c["danger"]};
}}
QToolButton[role="compact"] {{
    padding: 3px;
    border-radius: 6px;
}}
QToolButton[role="compact"]:hover {{ background: {c["surface_tint"]}; }}
QToolButton::menu-indicator {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    right: 5px;
}}

/* ------------------------------------------------------------- pushbutton */
QPushButton {{
    background: {c["surface"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 8px;
    padding: 7px 14px;
    min-height: 20px;
    color: {c["text"]};
    font-weight: 500;
}}
QPushButton:hover {{
    background: {c["surface_tint"]};
    border-color: #bfd4f5;
}}
QPushButton:pressed {{ background: {c["accent_soft"]}; }}
QPushButton:disabled {{ color: #aab5c5; background: {c["surface_soft"]}; }}
QPushButton[role="primary"] {{
    background: {c["accent"]};
    border: 1px solid {c["accent"]};
    color: #ffffff;
    font-weight: 600;
    padding: 8px 18px;
}}
QPushButton[role="primary"]:hover {{ background: {c["accent_dark"]}; border-color: {c["accent_dark"]}; }}
QPushButton[role="primary"]:pressed {{ background: #1e40af; }}
QPushButton[role="ghost"] {{
    background: transparent;
    border-color: transparent;
    color: {c["text_soft"]};
}}
QPushButton[role="ghost"]:hover {{
    background: {c["surface_tint"]};
    border-color: {c["border"]};
    color: {c["text"]};
}}
QPushButton[role="link"] {{
    background: transparent;
    border: none;
    color: {c["accent"]};
    padding: 3px 4px;
}}
QPushButton[role="link"]:hover {{ color: {c["accent_dark"]}; text-decoration: underline; }}

/* ----------------------------------------------------------------- inputs */
QLineEdit, QPlainTextEdit, QTextEdit {{
    background: {c["surface"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 8px;
    padding: 6px 9px;
    selection-background-color: #bfdbfe;
    selection-color: {c["text"]};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border: 1px solid {c["accent"]};
    background: #ffffff;
}}
QLineEdit:disabled, QPlainTextEdit:disabled {{ background: {c["surface_soft"]}; color: {c["muted"]}; }}
QLineEdit[readOnly="true"] {{ background: {c["surface_soft"]}; }}
QSpinBox, QDoubleSpinBox {{
    background: {c["surface"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 8px;
    padding: 5px 8px;
    min-height: 20px;
    selection-background-color: #bfdbfe;
    selection-color: {c["text"]};
}}
QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {c["accent"]}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    width: 16px;
    border: none;
    background: transparent;
}}
QAbstractSpinBox QLineEdit {{
    border: none;
    border-radius: 0;
    padding: 0 0 0 2px;
    background: transparent;
}}
QComboBox {{
    background: {c["surface"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 8px;
    padding: 5px 9px;
    min-height: 20px;
}}
QComboBox:hover {{ border-color: #bfd4f5; }}
QComboBox:focus {{ border: 1px solid {c["accent"]}; }}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {c["surface"]};
    border: 1px solid {c["border_strong"]};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {c["accent_soft"]};
    selection-color: {c["accent_dark"]};
    outline: none;
}}
QFontComboBox {{ padding-right: 8px; }}

/* ------------------------------------------------------------- checkboxes */
QCheckBox {{
    spacing: 8px;
    color: {c["text_soft"]};
    background: transparent;
}}
QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border: 1px solid {c["border_strong"]};
    border-radius: 5px;
    background: {c["surface"]};
}}
QCheckBox::indicator:hover {{ border-color: {c["accent"]}; }}
QCheckBox::indicator:checked {{
    background: {c["accent"]};
    border-color: {c["accent"]};
    image: url({check_icon});
}}
QCheckBox::indicator:disabled {{ background: {c["surface_soft"]}; border-color: {c["border"]}; }}

/* --------------------------------------------------------------- scrollbar */
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #c8d3e2;
    min-height: 30px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{ background: #a8b7cb; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #c8d3e2;
    min-width: 30px;
    border-radius: 4px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

/* ------------------------------------------------------------- components */
QFrame#insertPanel {{
    background: #fbfcff;
    border: none;
    border-right: 1px solid {c["border"]};
}}
QFrame#propertiesPanel {{
    background: {c["surface"]};
    border: none;
    border-left: 1px solid {c["border"]};
}}
QLabel#brandName {{
    font-size: 17px;
    font-weight: 700;
    color: {c["text"]};
}}
QLabel#brandTag {{
    font-size: 10px;
    color: {c["muted"]};
}}
QLabel#sectionLabel {{
    color: {c["muted"]};
    font-size: 10px;
    font-weight: 700;
}}
QLabel#fieldLabel {{
    color: {c["text_soft"]};
    font-size: 11px;
    font-weight: 500;
}}
QLabel#muted {{ color: {c["muted"]}; }}
QLabel#soft {{ color: {c["text_soft"]}; }}
QLabel#dialogTitle {{
    font-size: 20px;
    font-weight: 700;
    color: {c["text"]};
}}
QLabel#panelTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {c["text"]};
}}
QLabel#toolTitle {{ font-weight: 600; color: {c["text"]}; font-size: 12px; }}
QLabel#toolSub {{ color: {c["muted"]}; font-size: 10px; }}
QLabel#countPill {{
    background: {c["accent_soft"]};
    color: {c["accent_dark"]};
    border-radius: 8px;
    padding: 1px 7px;
    font-size: 10px;
    font-weight: 700;
}}
QLabel#kindPill {{
    background: {c["accent_soft"]};
    color: {c["accent_dark"]};
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 10px;
    font-weight: 700;
}}
QFrame#iconTile {{
    background: {c["accent_soft"]};
    border: 1px solid #dbeafe;
    border-radius: 12px;
}}
QFrame#card {{
    background: {c["surface"]};
    border: 1px solid {c["border"]};
    border-radius: 12px;
}}
QFrame#softCard {{
    background: {c["surface_soft"]};
    border: 1px solid {c["border"]};
    border-radius: 12px;
}}
QFrame#infoCard {{
    background: {c["surface_tint"]};
    border: 1px solid #dbeafe;
    border-radius: 12px;
}}
QFrame#tipCard {{
    background: #fffbeb;
    border: 1px solid #fde68a;
    border-radius: 12px;
}}
QFrame#summaryCard {{
    background: {c["accent_soft"]};
    border: 1px solid #dbeafe;
    border-radius: 12px;
}}
QFrame#toolbarSep {{
    background: {c["border"]};
    border: none;
    max-width: 1px;
}}
QFrame#divider {{
    background: {c["border"]};
    border: none;
    max-height: 1px;
}}
QPushButton#toolCard {{
    background: {c["surface"]};
    border: 1px solid {c["border"]};
    border-radius: 10px;
    padding: 7px 9px;
    text-align: left;
}}
QPushButton#toolCard:hover {{
    background: {c["surface_tint"]};
    border-color: #bfd4f5;
}}
QPushButton#toolCard:pressed {{ background: {c["accent_soft"]}; }}
QPushButton#toolCard QLabel {{ background: transparent; }}
QLabel#toolIcon {{
    background: {c["accent_soft"]};
    border-radius: 8px;
}}

/* ------------------------------------------------------------------- lists */
QListWidget {{
    background: transparent;
    border: none;
    padding: 1px;
    outline: none;
}}
QListWidget::item {{
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 7px 7px;
    margin: 1px 0;
    color: {c["text_soft"]};
}}
QListWidget::item:hover {{ background: {c["surface_tint"]}; }}
QListWidget::item:selected {{
    background: {c["accent_soft"]};
    border-color: #d4e4ff;
    color: {c["accent_dark"]};
}}

/* ------------------------------------------------------------- group boxes */
QGroupBox {{
    background: {c["surface"]};
    border: 1px solid {c["border"]};
    border-radius: 12px;
    margin-top: 16px;
    padding: 18px 14px 12px 14px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    color: {c["muted"]};
    font-size: 10px;
    font-weight: 700;
}}

/* ------------------------------------------------------------- status bar */
QStatusBar {{
    background: {c["surface"]};
    border-top: 1px solid {c["border"]};
    color: {c["muted"]};
    padding: 2px 8px;
}}
QStatusBar::item {{ border: none; }}
QFrame#printerPill {{
    background: {c["surface_soft"]};
    border: 1px solid {c["border"]};
    border-radius: 11px;
    padding: 2px 8px;
}}
QFrame#printerPill[state="ready"] {{ background: {c["success_soft"]}; border-color: #c9f0d7; }}
QFrame#printerPill[state="error"] {{ background: {c["danger_soft"]}; border-color: #fecaca; }}
QLabel#statusDot {{
    color: {c["muted"]};
    font-size: 14px;
    font-weight: 700;
}}
QLabel#printerText {{ color: {c["muted"]}; font-size: 11px; font-weight: 500; }}
QFrame#printerPill[state="ready"] QLabel#printerText {{ color: #15803d; }}
QFrame#printerPill[state="ready"] QLabel#statusDot {{ color: {c["success"]}; }}
QFrame#printerPill[state="error"] QLabel#printerText {{ color: #b91c1c; }}
QFrame#printerPill[state="error"] QLabel#statusDot {{ color: {c["danger"]}; }}

/* --------------------------------------------------------------- splitter */
QSplitter::handle {{ background: transparent; width: 1px; }}

/* --------------------------------------------------------------- progress */
QProgressBar {{
    background: {c["surface_soft"]};
    border: 1px solid {c["border"]};
    border-radius: 6px;
    height: 10px;
    text-align: center;
}}
QProgressBar::chunk {{ background: {c["accent"]}; border-radius: 5px; }}
QProgressDialog {{ background: {c["surface"]}; }}

/* ------------------------------------------------------------- scroll page */
QScrollArea#propertiesScroll {{ background: {c["surface"]}; }}
QWidget#propertiesInner {{ background: {c["surface"]}; }}
"""
