"""Run blocking printer I/O off the GUI thread."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal


class FuncWorker(QThread):
    progress = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, func, parent=None):
        super().__init__(parent)
        self._func = func

    def run(self) -> None:
        try:
            self.done.emit(self._func(lambda f, m: self.progress.emit(f, m)))
        except Exception as e:  # surfaced to the user as a message
            self.failed.emit(str(e) or e.__class__.__name__)
