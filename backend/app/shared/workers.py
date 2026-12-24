"""Process pool for CPU-heavy file building (PDF, big Excel): the web process keeps answering while a report is made.
PDF_WORKERS processes; 0 = in the request thread. Up to 2 × workers jobs are admitted, more wait PDF_QUEUE_SECONDS, then 503."""
import gc
import threading
from typing import Any, Callable

from ..config import get_settings

_state = {"pool": None, "slots": None}
_lock = threading.Lock()


def tune_gc(gen0: int) -> None:
    """Fewer garbage-collector passes (Settings.gc_gen0_threshold; 0 = Python's own), in the app process and in every worker process."""
    if gen0:
        gc.set_threshold(gen0, 10, 10)


def _pool():
    """(process pool, admission semaphore), created on first use. spawn: a clean interpreter, no forked threads / DB
    connections; max_tasks_per_child returns the reports' memory to the OS now and then."""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    with _lock:
        if _state["pool"] is None:
            n = get_settings().pdf_workers
            _state["pool"] = ProcessPoolExecutor(max_workers=n, mp_context=multiprocessing.get_context("spawn"), max_tasks_per_child=50,
                                                 initializer=tune_gc, initargs=(get_settings().gc_gen0_threshold,))
            _state["slots"] = threading.BoundedSemaphore(n * 2)
        return _state["pool"], _state["slots"]


def run(fn: Callable[..., Any], *args, **kwargs) -> Any:
    """fn(*args, **kwargs) in a worker process. fn is a module-level function that needs no DB session and no request
    context; arguments and result must pickle."""
    from concurrent.futures.process import BrokenProcessPool
    from fastapi import HTTPException
    if get_settings().pdf_workers <= 0:
        return fn(*args, **kwargs)
    pool, slots = _pool()
    if not slots.acquire(timeout=get_settings().pdf_queue_seconds):
        raise HTTPException(503, "Đang tạo nhiều báo cáo cùng lúc — thử lại sau ít phút.")
    try:
        return pool.submit(fn, *args, **kwargs).result()
    except BrokenProcessPool:                                  # a worker died (OOM): new pool next time, this one inline
        with _lock:
            _state["pool"] = None
        return fn(*args, **kwargs)
    finally:
        slots.release()
