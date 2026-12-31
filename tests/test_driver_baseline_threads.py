"""Worker-failure and warm-up handling in the multi-threaded driver benchmark."""

from __future__ import annotations

import importlib
import queue
import sys
import threading
import types
from pathlib import Path
from typing import Any, Callable, cast

import pytest

_ = sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if sys.platform == "win32" and "resource" not in sys.modules:
    # driver_baseline_bench imports resource only for getrusage in its CLI summary;
    # provide a minimal stub so the benchmark core can be tested on Windows too.
    sys.modules["resource"] = types.SimpleNamespace(
        RUSAGE_SELF=0,
        getrusage=lambda _who: types.SimpleNamespace(ru_maxrss=0),
    )
bench = cast(Any, importlib.import_module("scripts.driver_baseline_bench"))


class _FakeCursor:
    def __init__(self, fail_execute: Callable[[int, int], bool] | None, worker: int) -> None:
        self._fail_execute = fail_execute
        self._worker = worker
        self._row: tuple[int, str, str, int] | None = None

    def execute(self, sql: str, params: tuple[int]) -> None:
        pk = params[0]
        if self._fail_execute and self._fail_execute(self._worker, pk):
            raise RuntimeError(f"query refused for worker {self._worker} on pk {pk}")
        self._row = bench.EXPECTED[pk - 1]

    def fetchone(self) -> tuple[int, str, str, int] | None:
        return self._row

    def close(self) -> None:
        pass


class _FakeConnection:
    def __init__(
        self,
        worker: int,
        fail_cursor: Callable[[int], bool] | None,
        fail_execute: Callable[[int, int], bool] | None,
    ) -> None:
        self._worker = worker
        self._fail_cursor = fail_cursor
        self._fail_execute = fail_execute
        self.closed = False

    def cursor(self) -> _FakeCursor:
        if self._fail_cursor and self._fail_cursor(self._worker):
            raise RuntimeError(f"cursor refused for worker {self._worker}")
        return _FakeCursor(self._fail_execute, self._worker)

    def commit(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


class _FakeDriver:
    def __init__(
        self,
        fail_cursor: Callable[[int], bool] | None = None,
        fail_execute: Callable[[int, int], bool] | None = None,
    ) -> None:
        self.fail_cursor = fail_cursor
        self.fail_execute = fail_execute
        self.connections: list[_FakeConnection] = []

    def connect(self) -> _FakeConnection:
        conn = _FakeConnection(len(self.connections), self.fail_cursor, self.fail_execute)
        self.connections.append(conn)
        return conn


def _call_with_timeout(drv: _FakeDriver, *, rounds: int = 1, warmup_rounds: int = 1) -> Any:
    """Run bench_threads in a daemon thread so a broken barrier cannot hang the suite."""
    result: queue.Queue[tuple[BaseException | None, Any]] = queue.Queue(maxsize=1)

    def run() -> None:
        try:
            result.put((None, bench.bench_threads(drv, 3, 4, rounds, warmup_rounds)))
        except BaseException as exc:  # noqa: BLE001 - forwarded to the caller
            result.put((exc, None))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=15)
    if thread.is_alive():
        pytest.fail("bench_threads hung: barrier was not aborted on worker failure")
    exc, value = result.get_nowait()
    if exc is not None:
        raise exc
    return value


def test_worker_cursor_failure_raises_original_error_and_closes_all_connections() -> None:
    drv = _FakeDriver(fail_cursor=lambda w: w == 0)

    with pytest.raises(RuntimeError, match="cursor refused for worker 0"):
        _call_with_timeout(drv)

    assert len(drv.connections) == 3
    assert all(conn.closed for conn in drv.connections)


def test_worker_query_failure_after_barrier_raises_original_error() -> None:
    drv = _FakeDriver(fail_execute=lambda w, _pk: w == 1)

    with pytest.raises(RuntimeError, match="query refused for worker 1"):
        _call_with_timeout(drv)

    assert len(drv.connections) == 3
    assert all(conn.closed for conn in drv.connections)


def test_successful_run_excludes_warmup_rounds() -> None:
    drv = _FakeDriver()
    result = _call_with_timeout(drv, rounds=2, warmup_rounds=1)

    assert result["queries_per_round"] == 12
    assert result["verified_rows"] == 24
    assert len(result["round_wall"]["samples_ns"]) == 2
    assert result["query_latency"]["stats"]["n"] == 24
    assert all(conn.closed for conn in drv.connections)
