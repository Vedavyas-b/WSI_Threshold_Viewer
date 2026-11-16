"""Worker-side mask reuse: active leases, bounded idle LRU, coalesced requests.

No threads are created here. acquire() blocks and belongs on a pipeline worker,
never the GUI thread. A factory receives a shared cancellation token; callers
may independently cancel their own wait. Only one factory runs at a time.
"""
from collections import OrderedDict
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
import threading

from tissue_masks import MaskResult, check_cancel

DEFAULT_IDLE_BYTES = 128*1024*1024


@dataclass
class _Active:
    result: MaskResult
    users: int = 0


@dataclass
class _Pending:
    waiters: dict = field(default_factory=dict)
    done: threading.Event = field(default_factory=threading.Event)
    invalidated: bool = False
    result: object = None
    error: object = None


class _SharedCancel:
    def __init__(self, session, pending):
        self.session, self.pending = session, pending

    def is_set(self):
        with self.session._lock:
            return self.pending.invalidated or not any(
                token is None or not token.is_set() for token in self.pending.waiters.values())


class MaskLease:
    """Keep one per consuming pane/study; close on replacement/tab close.

    Duplicates acquire their own lease. Their arrays are shared and immutable.
    Explicit close/context management, not garbage collection, defines ownership.
    """
    def __init__(self, session, record):
        self._session, self._record = session, record

    @property
    def result(self):
        if self._record is None:
            raise RuntimeError('Mask lease is closed.')
        return self._record.result

    def close(self):
        self._session._release(self)

    def clone(self):
        """Another consumer of already loaded pixels; no source stat or read."""
        with self._session._lock:
            if self._record is None:
                raise RuntimeError('Mask lease is closed.')
            self._record.users += 1
            return MaskLease(self._session, self._record)

    def __enter__(self):
        return self.result

    def __exit__(self, *_):
        self.close()


class MaskSession:
    def __init__(self, idle_limit=DEFAULT_IDLE_BYTES):
        if idle_limit < 0:
            raise ValueError('Mask reuse budget cannot be negative.')
        self.idle_limit = idle_limit
        self._lock = threading.Lock()
        self._generation = threading.Lock()
        self._active = {}
        self._idle = OrderedDict()
        self._idle_bytes = 0
        self._pending = {}

    @property
    def idle_bytes(self):
        with self._lock:
            return self._idle_bytes

    def _lease(self, result):
        key = result.key
        idle = self._idle.pop(key, None)
        if idle is not None:
            self._idle_bytes -= idle.pixels.nbytes
        record = self._active.get(key)
        if record is None:
            record = self._active[key] = _Active(result)
        record.users += 1
        return MaskLease(self, record)

    def _release(self, lease):
        with self._lock:
            record = lease._record
            if record is None:
                return
            lease._record = None
            record.users -= 1
            result = record.result
            if record.users or self._active.get(result.key) is not record:
                return
            del self._active[result.key]
            size = result.pixels.nbytes
            if size <= self.idle_limit:
                self._idle[result.key] = result
                self._idle_bytes += size
                while self._idle_bytes > self.idle_limit:
                    _, old = self._idle.popitem(last=False)
                    self._idle_bytes -= old.pixels.nbytes

    def clear(self):
        """Forget reuse; active leases stay valid. Cancel pending computations."""
        with self._lock:
            self._idle.clear()
            self._idle_bytes = 0
            self._active.clear()
            for pending in self._pending.values():
                pending.invalidated = True

    def acquire(self, key, factory, cancel=None):
        """Return an independent lease; factory(shared_cancel) returns MaskResult.

        Capture key before the analysis read. Verify source freshness even for
        cache hits. Failed/cancelled computations are never retained. A cancelled
        producer can still finish for other waiting callers who need the result.
        """
        check_cancel(cancel)
        key.verify_source()
        waiter = object()
        with self._lock:
            check_cancel(cancel)
            record = self._active.get(key)
            if record is not None:
                return self._lease(record.result)
            result = self._idle.pop(key, None)
            if result is not None:
                self._idle_bytes -= result.pixels.nbytes
                return self._lease(result)
            pending = self._pending.get(key)
            owner = pending is None
            if owner:
                pending = self._pending[key] = _Pending()
            pending.waiters[waiter] = cancel
        try:
            if owner:
                shared = _SharedCancel(self, pending)
                try:
                    # Serialize expensive work across different keys too.
                    while not self._generation.acquire(timeout=.05):
                        check_cancel(shared)
                    try:
                        check_cancel(shared)
                        result = factory(shared)
                        check_cancel(shared)
                        if not isinstance(result, MaskResult) or result.key != key:
                            raise ValueError('Mask factory returned an incompatible result.')
                        key.verify_source()
                        with self._lock:
                            if pending.invalidated:
                                raise CancelledError('Mask session cleared.')
                            pending.result = result
                            # A live record bridges completion and waiting consumers.
                            self._active[key] = _Active(result)
                    finally:
                        self._generation.release()
                except BaseException as exc:
                    pending.error = exc
                finally:
                    with self._lock:
                        pending.done.set()
            else:
                while not pending.done.wait(.05):
                    check_cancel(cancel)
            check_cancel(cancel)
            if pending.error is not None:
                raise pending.error
            key.verify_source()
            with self._lock:
                if pending.invalidated:
                    raise CancelledError('Mask session cleared.')
                return self._lease(pending.result)
        finally:
            with self._lock:
                pending.waiters.pop(waiter, None)
                if not pending.waiters and pending.done.is_set():
                    self._pending.pop(key, None)
                    # Nobody claimed the result (e.g. cancellation at completion).
                    record = self._active.get(key)
                    if record is not None and record.users == 0:
                        del self._active[key]
