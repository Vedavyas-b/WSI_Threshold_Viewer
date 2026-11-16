"""Background jobs: run slow work in Qt's thread pool and report back on the UI thread.

Only the plumbing lives here; what each job does is up to its caller.
"""
import traceback
from concurrent.futures import CancelledError

from PySide6 import QtCore as C


def plain_message(exc):
    """What went wrong, in words the user can act on.

    The input checks raise ValueError with such a message already. Other errors
    are described by what the user can do about them; their technical details
    (the exception and traceback) go to the log only.
    """
    if isinstance(exc,UnicodeDecodeError):
        return 'The file is not plain UTF-8 text. If it is a CSV, save it again as "CSV UTF-8" and load it again.'
    if isinstance(exc,ValueError):
        return str(exc)
    if isinstance(exc,FileNotFoundError):
        return 'The file was not found. It may have been moved, renamed or deleted; select it again.'
    if isinstance(exc,PermissionError):
        return ('Access to the file was denied. Close it if another program has it open, '
                'or check that you can open its folder.')
    if isinstance(exc,MemoryError):
        return 'There was not enough memory to finish. Close other tabs or programs and try again.'
    if isinstance(exc,OSError):
        return ('The file could not be read. Check that it is a complete, valid file and that '
                'its drive or network share is still connected.')
    return ('Something unexpected went wrong. Try again; if it happens again, send the log file '
            'to the developer (About, then Open Log Folder).')


class Signals(C.QObject):
    done = C.Signal(object)
    error = C.Signal(str,str)       # message for the user, full traceback for the log
    progress = C.Signal(float)      # fraction done, 0 to 1
    stage = C.Signal(str)
    cancelled = C.Signal()


class Job(C.QRunnable):
    """Run function in the thread pool. With progress=True, function receives a
    callback to report the fraction done. With stages=True as well, receives
    (stage_callback, progress_callback)."""
    def __init__(self, function, progress=False, stages=False):
        super().__init__()
        self.function = function
        self.reports_progress = progress
        self.reports_stages = stages
        self.signals = Signals()

    def run(self):
        try:
            if self.reports_stages and self.reports_progress:
                result = self.function(self.signals.stage.emit,self.signals.progress.emit)
            elif self.reports_stages:
                result = self.function(self.signals.stage.emit)
            elif self.reports_progress:
                result = self.function(self.signals.progress.emit)
            else:
                result = self.function()
            self.signals.done.emit(result)
        except CancelledError:
            self.signals.cancelled.emit()
        except Exception as exc:
            self.signals.error.emit(plain_message(exc),traceback.format_exc())
