"""GUI entry point."""
from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtWidgets import QApplication

from . import theme
from .main_window import MainWindow


def run(path: Optional[str] = None) -> int:
    app = QApplication(sys.argv[:1])
    app.setApplicationName("qllabel")
    app.setApplicationDisplayName("qllabel")
    app.setDesktopFileName("qllabel")
    theme.install(app)
    win = MainWindow(path=path)
    win.show()
    return app.exec()
