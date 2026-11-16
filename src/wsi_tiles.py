"""Application-wide, bounded tile cache with background OpenSlide reads.

QImage decoding runs in workers; QPixmap creation belongs to the GUI thread.
The store's workers share one open handle per shown WSI (see SlideHandles); a
job run on its own opens and closes its handles. Obsolete queued requests are dropped.
"""
from collections import OrderedDict
from contextlib import ExitStack
import logging
import threading
import time

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

LOG = logging.getLogger('app.tiles')
RETRY_AFTER = 5.   # seconds before tiles whose reads failed are requested again
MAX_FAILURES = 3   # failed jobs per tile before automatic retries stop (two reads/job)


class SlideHandles:
    """Open WSIs shared by the tile workers: one handle per loaded source, opened
    once instead of for every job, which matters on a network share. OpenSlide
    handles allow concurrent reads. A handle is closed when no job uses it any
    more and it is broken (replaced for later jobs) or its WSI is no longer shown."""

    def __init__(self):
        self.lock = threading.Lock()
        self.current = {}   # source token -> (slide, closer) that new jobs use
        self.users = {}     # id(slide) -> [slide, closer, jobs using it]
        self.shown = None   # None for standalone jobs; otherwise updated by the store

    def acquire(self,openslide,source):
        with self.lock:
            if source.token in self.current:
                return self.use(*self.current[source.token])
        opened = self.open(openslide,source)   # slow on a share: outside the lock
        with self.lock:
            # A pane can disappear while open() is blocked. Give this job an
            # owned lease, but do not retain that late handle for future jobs.
            existing = (opened if self.shown is not None and source.token not in self.shown
                        else self.current.setdefault(source.token,opened))
            slide = self.use(*existing)
        if existing is not opened:
            opened[1].close()   # another worker opened it first
        return slide

    def use(self,slide,closer):
        entry = self.users.setdefault(id(slide),[slide,closer,0])
        entry[2] += 1
        return slide

    @staticmethod
    def open(openslide,source):
        closer = ExitStack()
        try:
            slide = closer.enter_context(openslide.OpenSlide(source.path))
            if (tuple(slide.dimensions) != source.dimensions
                    or tuple(slide.level_dimensions) != source.level_dimensions
                    or tuple(slide.level_downsamples) != source.downsamples):
                raise ValueError('WSI pyramid changed since the analysis image was loaded.')
        except BaseException:
            closer.close()
            raise
        return slide,closer

    def release(self,token,slide,broken=False):
        """Return a handle after a job. OpenSlide errors latch on a handle, so a
        broken one is never given out again."""
        with self.lock:
            current = self.current.get(token)
            if broken and current is not None and current[0] is slide:
                del self.current[token]
                current = None
            entry = self.users[id(slide)]
            entry[2] -= 1
            if entry[2]:
                return
            del self.users[id(slide)]
            if current is not None and current[0] is slide:
                return   # kept open for the next job
        entry[1].close()

    def retire(self,shown):
        """Close the handles of WSIs no view shows; one still in use closes when
        its job ends."""
        closing = []
        with self.lock:
            self.shown = frozenset(shown)
            for token in [token for token in self.current if token not in shown]:
                slide,closer = self.current.pop(token)
                if id(slide) not in self.users:
                    closing.append(closer)
        for closer in closing:
            closer.close()


class TileSignals(C.QObject):
    done = C.Signal(object)


class TileJob(C.QRunnable):
    def __init__(self,source,requests,handles=None):
        super().__init__()
        self.source,self.requests = source,requests
        self.handles = handles
        self.signals = TileSignals()
        self.cancel = threading.Event()
        self.temporary = False   # the reads failed even after a retry: worth trying later
        self.failed_keys = {}    # only regions actually attempted and unreadable

    def run(self):
        images,error = [],None
        handles = self.handles or SlideHandles()
        try:
            import openslide
            retryable = (OSError,getattr(openslide,'OpenSlideError',OSError))
            # Isolate each region: a bad tile must not starve later requests.
            # Broken handles are replaced before the next attempt/region.
            for request in self.requests:
                if self.cancel.is_set():
                    break
                for attempt in range(2):
                    if self.cancel.is_set():
                        break
                    try:
                        image = self.read_image(openslide,handles,request)
                        if image is None:  # cancelled while the handle was opening
                            break
                        images.append((request[0],image))
                        break
                    except retryable as exc:
                        if self.cancel.is_set():
                            break
                        if attempt == 1:
                            self.failed_keys[request[0]] = str(exc)
                        elif self.cancel.wait(.15):
                            break
            if self.failed_keys and not self.cancel.is_set():
                self.temporary = True
                error = next(iter(self.failed_keys.values())) or 'WSI region read failed.'
        except Exception as exc:
            if not self.cancel.is_set():
                error = str(exc) or type(exc).__name__
        finally:
            if self.handles is None:
                handles.retire(set())
        self.signals.done.emit((self,images,error))

    def read_image(self,openslide,handles,request):
        key,location,size,_ = request
        slide = handles.acquire(openslide,self.source)
        broken = False
        try:
            if self.cancel.is_set():
                return None
            with slide.read_region(location,key[1],size) as rgba:
                # Same white-background convention as the analysis image.
                from PIL import Image
                with Image.new('RGB',size,'white') as rgb:
                    with rgba.getchannel('A') as alpha:
                        rgb.paste(rgba,mask=alpha)
                    # Box-reduce between stored levels (see WsiSource.tiles).
                    tile = rgb.reduce(key[4]) if key[4] > 1 else rgb
                    try:
                        width,height = tile.size
                        data = tile.tobytes()
                    finally:
                        if tile is not rgb:
                            tile.close()
            image = G.QImage(data,width,height,width*3,G.QImage.Format_RGB888).copy()
            if image.isNull():
                raise MemoryError('Unable to allocate a decoded WSI tile.')
            return image
        except BaseException:
            broken = True
            raise
        finally:
            handles.release(self.source.token,slide,broken)


class TileStore(C.QObject):
    available = C.Signal(object)
    failed = C.Signal(str,str)        # the source cannot be used: (token, message)
    unavailable = C.Signal(str)       # some tiles could not be read for now: token
    exhausted = C.Signal(str)         # automatic retries stopped for some tiles

    def __init__(self,parent=None,budget=128*1024*1024):
        super().__init__(parent)
        self.budget,self.bytes = budget,0
        self.cache = OrderedDict()
        self.clients = {}
        self.shown = {}                   # client -> token of the WSI it shows
        self.handles = SlideHandles()
        self.retry_after = RETRY_AFTER
        self.unavailable_until = {}       # key -> monotonic time it may be read again
        self.failures = {}                # key -> unsuccessful jobs; capped at MAX_FAILURES
        self.pending = OrderedDict()
        self.running = []
        self.errors = set()
        self.pool = C.QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.pump = C.QTimer(self)
        self.pump.setSingleShot(True)
        self.pump.timeout.connect(self.dispatch)

    def get(self,key):
        image = self.cache.get(key)
        if image is not None:
            self.cache.move_to_end(key)
        return image

    def detail_status(self,keys):
        counts = [self.failures.get(key,0) for key in keys]
        if any(count >= MAX_FAILURES for count in counts):
            return 'Some high-resolution regions remain unavailable; reload the input to retry.'
        if any(count > 0 for count in counts):
            return 'Some high-resolution detail could not be read; retrying shortly.'
        return None

    def request(self,client,source,requests):
        keys = {r[0] for r in requests}
        if keys:
            self.clients[client] = keys
        else:
            self.clients.pop(client,None)
        # A view zoomed out to the overview still shows its WSI: keep the handle.
        if source is not None:
            self.shown[client] = source.token
        else:
            self.shown.pop(client,None)
        self.handles.retire(set(self.shown.values()))
        now = time.monotonic()
        self.unavailable_until = {key:until for key,until in self.unavailable_until.items() if until > now}
        wanted = set().union(*self.clients.values()) if self.clients else set()
        self.pending = OrderedDict((k,v) for k,v in self.pending.items() if k in wanted)
        inflight = {r[0] for job in self.running for r in job.requests if not job.cancel.is_set()}
        for job in self.running:
            if not any(r[0] in wanted for r in job.requests):
                job.cancel.set()
        if source is not None and source.token not in self.errors:
            for request in requests:
                key = request[0]
                if (key not in self.cache and key not in inflight and key not in self.unavailable_until
                        and self.failures.get(key,0) < MAX_FAILURES):
                    self.pending[key] = source,request
        if self.pending:
            self.pump.start(0)

    def release(self,client):
        self.request(client,None,[])

    def dispatch(self):
        while self.pending and len(self.running) < 2:
            _,(source,_) = next(iter(self.pending.items()))
            requests = []
            for key,(owner,request) in list(self.pending.items()):
                if owner.token == source.token:
                    requests.append(request)
                    del self.pending[key]
                    if len(requests) == 4:
                        break
            job = TileJob(source,requests,self.handles)
            job.signals.done.connect(self.finished)
            self.running.append(job)
            self.pool.start(job)

    @C.Slot(object)
    def finished(self,result):
        job,images,error = result
        self.running.remove(job)
        if error and not job.cancel.is_set() and getattr(job,'temporary',False):
            # Only actually failed regions consume a retry budget. Healthy
            # regions and unattempted/cancelled work are never paused here.
            until = time.monotonic()+self.retry_after
            retrying,exhausted = False,False
            for key in job.failed_keys:
                self.failures[key] = min(MAX_FAILURES,self.failures.get(key,0)+1)
                if self.failures[key] < MAX_FAILURES:
                    self.unavailable_until[key] = until
                    retrying = True
                else:
                    self.unavailable_until.pop(key,None)
                    exhausted = True
            LOG.warning('WSI detail temporarily unavailable: %s\n%s',error,job.source.path)
            if retrying:
                self.unavailable.emit(job.source.token)
            if exhausted:
                self.exhausted.emit(job.source.token)
        elif error and not job.cancel.is_set():
            token = job.source.token
            self.errors.add(token)
            self.pending = OrderedDict((k,v) for k,v in self.pending.items() if k[0] != token)
            LOG.warning('WSI detail unavailable: %s\n%s',error,job.source.path)
            self.failed.emit(token,error)
        # A late result can be cached, but only interested current views display it.
        for key,image in images:
            self.failures.pop(key,None)
            self.unavailable_until.pop(key,None)
            previous = self.cache.pop(key,None)
            if previous is not None:
                self.bytes -= previous.sizeInBytes()
            self.cache[key] = image
            self.bytes += image.sizeInBytes()
            while self.bytes > self.budget and self.cache:
                _,old = self.cache.popitem(last=False)
                self.bytes -= old.sizeInBytes()
            self.available.emit(key)
        self.dispatch()


def tile_store():
    app = W.QApplication.instance()
    store = getattr(app,'wsi_tile_store',None)
    if store is None:
        store = app.wsi_tile_store = TileStore(app)
    return store
