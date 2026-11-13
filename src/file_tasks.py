"""Background jobs: run slow work in Qt's thread pool and report back on the UI thread.

Only the plumbing lives here; what each job does is up to its caller.
"""
import traceback

from PySide6 import QtCore as C


class Signals(C.QObject):
    done = C.Signal(object)
    error = C.Signal(str,str)       # message for the user, full traceback for the log
    progress = C.Signal(float)      # fraction done, 0 to 1


class Job(C.QRunnable):
    """Run function in the thread pool. With progress=True, function receives a
    callback to report the fraction done."""
    def __init__(self, function, progress=False):
        super().__init__()
        self.function = function
        self.reports_progress = progress
        self.signals = Signals()

    def run(self):
        try:
            if self.reports_progress:
                result = self.function(self.signals.progress.emit)
            else:
                result = self.function()
            self.signals.done.emit(result)
        except Exception as exc:
            self.signals.error.emit(str(exc),traceback.format_exc())
