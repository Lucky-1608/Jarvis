"""
Jarvis OS — Bounded Daemon Tool Runner.

Executes synchronous tool functions on a fixed-size pool of daemon threads with
strict queue backpressure. Python cannot forcibly cancel a blocked thread, so
creating a fresh ThreadPoolExecutor per call leaks non-daemon threads whenever
a sync tool times out. This pool guarantees:
1. Hard cap on live worker threads (``max_workers``) and queued work (``max_pending``).
2. Daemon workers so interpreter exit is never blocked by hung third-party code.
3. Immediate ``ToolBackpressureError`` when saturated instead of thread leaks.
"""

from __future__ import annotations

import asyncio
import atexit
import concurrent.futures
import queue
import threading
from collections.abc import Callable
from typing import Any, TypeVar

T = TypeVar("T")

DEFAULT_MAX_WORKERS = 8
DEFAULT_MAX_PENDING = 16
_STOP_SENTINEL = object()


class ToolBackpressureError(RuntimeError):
    """Raised when the bounded tool runner queue is saturated."""


class BoundedToolRunner:
    """Bounded daemon worker pool with backpressure for synchronous tools."""

    def __init__(
        self,
        max_workers: int = DEFAULT_MAX_WORKERS,
        max_pending: int = DEFAULT_MAX_PENDING,
        *,
        name_prefix: str = "jarvis-tool",
    ) -> None:
        self._max_workers = max(1, int(max_workers))
        self._max_pending = max(1, int(max_pending))
        self._name_prefix = name_prefix
        self._queue: queue.Queue[Any] = queue.Queue(maxsize=self._max_pending)
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()
        self._closed = False
        self._active = 0

    @property
    def max_workers(self) -> int:
        return self._max_workers

    @property
    def max_pending(self) -> int:
        return self._max_pending

    @property
    def worker_count(self) -> int:
        with self._lock:
            return len(self._threads)

    @property
    def pending_count(self) -> int:
        return self._queue.qsize()

    def _ensure_started(self) -> None:
        with self._lock:
            if self._closed:
                raise RuntimeError("BoundedToolRunner is shut down")
            if self._threads:
                return
            for idx in range(self._max_workers):
                t = threading.Thread(
                    target=self._worker_loop,
                    name=f"{self._name_prefix}-{idx}",
                    daemon=True,
                )
                t.start()
                self._threads.append(t)

    def _worker_loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is _STOP_SENTINEL:
                    return
                future, fn, args, kwargs = item
                if not future.set_running_or_notify_cancel():
                    continue
                with self._lock:
                    self._active += 1
                try:
                    future.set_result(fn(*args, **kwargs))
                except BaseException as exc:
                    future.set_exception(exc)
                finally:
                    with self._lock:
                        self._active -= 1
            finally:
                self._queue.task_done()

    def submit(
        self,
        fn: Callable[..., T],
        *args: Any,
        **kwargs: Any,
    ) -> concurrent.futures.Future[T] | None:
        """Submit *fn* to the bounded pool; returns ``None`` if queue is full."""
        self._ensure_started()
        future: concurrent.futures.Future[T] = concurrent.futures.Future()
        try:
            self._queue.put_nowait((future, fn, args, kwargs))
        except queue.Full:
            return None
        return future

    def run_sync(
        self,
        fn: Callable[..., T],
        *args: Any,
        timeout_s: float = 30.0,
        **kwargs: Any,
    ) -> T:
        """Run *fn* synchronously with timeout and backpressure."""
        fut = self.submit(fn, *args, **kwargs)
        if fut is None:
            raise ToolBackpressureError("Tool runner queue is full; rejecting call.")
        try:
            return fut.result(timeout=timeout_s)
        except concurrent.futures.TimeoutError as exc:
            fut.cancel()
            raise TimeoutError(f"Synchronous tool timed out after {timeout_s}s") from exc

    async def run_async(
        self,
        fn: Callable[..., T],
        *args: Any,
        timeout_s: float = 30.0,
        **kwargs: Any,
    ) -> T:
        """Await a synchronous tool function on the bounded daemon pool."""
        fut = self.submit(fn, *args, **kwargs)
        if fut is None:
            raise ToolBackpressureError("Tool runner queue is full; rejecting call.")
        wrapped = asyncio.wrap_future(fut)
        try:
            return await asyncio.wait_for(wrapped, timeout=timeout_s)
        except TimeoutError:
            fut.cancel()
            raise

    def shutdown(self) -> None:
        """Cancel queued work and signal idle workers to exit without blocking on hung code."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            while True:
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
                if item is not _STOP_SENTINEL:
                    future, _, _, _ = item
                    future.cancel()
                self._queue.task_done()
            for _ in self._threads:
                try:
                    self._queue.put_nowait(_STOP_SENTINEL)
                except queue.Full:
                    break


bounded_tool_runner = BoundedToolRunner(DEFAULT_MAX_WORKERS, DEFAULT_MAX_PENDING)
atexit.register(bounded_tool_runner.shutdown)

__all__ = [
    "BoundedToolRunner",
    "DEFAULT_MAX_PENDING",
    "DEFAULT_MAX_WORKERS",
    "ToolBackpressureError",
    "bounded_tool_runner",
]
