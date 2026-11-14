"""Application logging: one rolling, readable log file per user.

Logs live in %LOCALAPPDATA%\\WSIAnomalyHeatmapVisualizer\\logs\\, never in the
project folder or on a network share. The installed app writes wsi_viewer.log
and source runs write wsi_viewer-dev.log, so the two never mix. Each file rolls
over at 1 MB and keeps 3 older files (.log.1 to .log.3).

    LOG = logging.getLogger('app.save')     # logger name -> area label (AREAS)
    LOG.info('Saved visualization\\n%s', path)
    LOG.log(NOTE, 'Inputs changed during reconstruction')

Distances and other data values are never logged; only actions, file paths,
counts and errors.
"""
import logging
import logging.handlers
import os
import sys
import threading
from datetime import datetime
from pathlib import Path

NOTE = 25   # Worth knowing, but not a problem.
logging.addLevelName(NOTE, 'NOTE')

LEVEL_LABELS = {logging.DEBUG:'DEBUG', logging.INFO:'', NOTE:'NOTE',
                logging.WARNING:'WARN', logging.ERROR:'ERROR', logging.CRITICAL:'CRASH'}
AREAS = {'app':'App', 'app.load':'Load', 'app.build':'Build', 'app.render':'Render',
         'app.save':'Save', 'app.export':'Export', 'app.import':'Import'}
LOG_FOLDER_NAME = 'WSIAnomalyHeatmapVisualizer'
MAX_BYTES = 1_000_000
BACKUP_COUNT = 3
RULE = '='*70


def log_folder():
    """The per-user log folder (it may not exist yet)."""
    base = os.environ.get('LOCALAPPDATA')
    root = Path(base) if base else Path.home()/'.local'/'state'
    return root/LOG_FOLDER_NAME/'logs'


class ReadableFormatter(logging.Formatter):
    """time  LEVEL  Area      message, with extra lines indented underneath.

    A blank line starts each new action (another area, or a pause of more
    than a second), and a date line is added when a run passes midnight.
    Give each handler its own formatter, because it remembers the last line.
    """
    def __init__(self):
        super().__init__()
        self.last_area = self.last_time = self.last_day = None

    def format(self, record):
        # The rolling file handler formats each record twice (to measure, then
        # to write); return the same text so action spacing is decided once.
        cache = record.__dict__.setdefault('_readable', {})
        if id(self) not in cache:
            cache[id(self)] = self._format(record)
        return cache[id(self)]

    def _format(self, record):
        moment = datetime.fromtimestamp(record.created)
        if getattr(record, 'header', False):
            self.last_area, self.last_time, self.last_day = None, None, moment.date()
            return f'\n{RULE}\n {moment:%Y-%m-%d}  {record.getMessage()}\n{RULE}'
        area = AREAS.get(record.name, record.name.rpartition('.')[2].title())
        lines = record.getMessage().splitlines() or ['']
        if record.exc_info:
            lines += self.formatException(record.exc_info).splitlines()
        before = []
        if self.last_day is not None and moment.date() != self.last_day:
            before += ['', f' {moment:%Y-%m-%d}']
        elif self.last_time is not None and (area != self.last_area or record.created-self.last_time > 1):
            before.append('')
        self.last_area, self.last_time, self.last_day = area, record.created, moment.date()
        head = f'{moment:%H:%M:%S}  {LEVEL_LABELS.get(record.levelno, record.levelname):5}  {area:8}  '
        body = [head+lines[0]] + [' '*len(head)+line for line in lines[1:]]
        return '\n'.join(before+body)


def log_safely(call, *args, **kwargs):
    """Run a logging call; a logging failure must never break a working action."""
    try:
        call(*args, **kwargs)
    except Exception:
        pass


def log_uncaught_exceptions(exc_type, exc, traceback):
    """sys.excepthook: record unexpected errors, including ones in Qt slots."""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc, traceback)
        return
    log_safely(logging.getLogger('app').critical, 'Unexpected error', exc_info=(exc_type, exc, traceback))
    if sys.stderr is not None:
        sys.__excepthook__(exc_type, exc, traceback)


def _log_thread_exception(args):
    log_uncaught_exceptions(args.exc_type, args.exc_value, args.exc_traceback)


def setup_logging(title, development=False):
    """Start logging for this run and return the log file path, or None.

    If the log folder cannot be created the app still runs, without a file.
    Source runs also print the same lines to the console.
    """
    logging.raiseExceptions = False
    logger = logging.getLogger('app')
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    path = None
    try:
        folder = log_folder()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder/('wsi_viewer-dev.log' if development else 'wsi_viewer.log')
        handler = logging.handlers.RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding='utf-8')
        handler.setFormatter(ReadableFormatter())
        logger.addHandler(handler)
    except OSError:
        path = None
    if development and sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(ReadableFormatter())
        logger.addHandler(console)
    log_safely(logger.info, f'{title} started', extra={'header':True})
    sys.excepthook = log_uncaught_exceptions
    threading.excepthook = _log_thread_exception
    return path
