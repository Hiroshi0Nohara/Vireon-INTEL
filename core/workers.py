"""
Worker pool for isolated research/crawl execution (cua-style ephemeral workers).

Architecture note (from trycua/cua): heavy or untrusted jobs run in isolated
execution contexts. On a single node this is a bounded thread pool with each
worker holding its own SQLite connection (SQLite serializes writes, so isolation
is achieved without contention on the default connection). The pool is designed
so a container/VM transport can be swapped in without changing call sites:

    pool = WorkerPool(max_workers=N)
    results = pool.map(fn, items)   # fn is pure (I/O per item)

Every task returns a {ok, value|error} envelope; a failing task never raises
into the caller.
"""

import logging
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Iterable, List, Dict

logger = logging.getLogger(__name__)


class IsolatedConnection:
    """A worker-scoped SQLite connection (one per worker thread)."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._local = threading.local()

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.db_path, check_same_thread=False)
            c.row_factory = sqlite3.Row
            self._local.conn = c
        return c

    def close(self):
        c = getattr(self._local, "conn", None)
        if c:
            c.close()
            self._local.conn = None


class WorkerPool:
    """Bounded worker pool that runs jobs in isolation with per-task error envelopes."""

    def __init__(self, max_workers: int = 4, db_path: str = None):
        self.max_workers = max_workers
        from config import Config
        self.db_path = db_path or Config().DATABASE_PATH
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="vireon-worker")

    def submit(self, fn: Callable[..., Any], *args, **kwargs):
        """Submit one task; returns a future producing {ok, value|error}."""
        def _run():
            try:
                return {"ok": True, "value": fn(*args, **kwargs)}
            except Exception as exc:  # pragma: no cover
                logger.error("worker task failed: %s", exc)
                return {"ok": False, "error": str(exc)}
        return self._pool.submit(_run)

    def map(self, fn: Callable[[Any], Any], items: Iterable[Any],
            ordered: bool = True) -> List[Dict[str, Any]]:
        """Run fn over items in parallel; returns envelopes (in input order)."""
        futures = {self.submit(fn, it): i for i, it in enumerate(items)}
        results = [None] * len(futures)
        for fut in as_completed(futures):
            idx = futures[fut]
            try:
                results[idx] = fut.result()
            except Exception as exc:  # pragma: no cover
                results[idx] = {"ok": False, "error": str(exc)}
        return results

    def shutdown(self, wait: bool = True):
        self._pool.shutdown(wait=wait)


# module-level default pool (lazy)
_default_pool = None
_pool_lock = threading.Lock()


def get_pool(max_workers: int = None) -> WorkerPool:
    global _default_pool
    if _default_pool is None:
        with _pool_lock:
            if _default_pool is None:
                n = max_workers or 4
                _default_pool = WorkerPool(max_workers=n)
    return _default_pool
