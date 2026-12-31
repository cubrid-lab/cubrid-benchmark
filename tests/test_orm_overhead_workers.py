"""Offline check of the ORM overhead workers' throughput (issue #152)."""

from __future__ import annotations

import importlib.util
import sys
import time
import types
from pathlib import Path

WORKERS = Path(__file__).resolve().parents[1] / "experiments" / "orm-overhead" / "workers"


class _FakeCursor:
    def execute(self, *args, **kwargs):
        time.sleep(0.001)

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    def close(self):
        pass


class _FakeConn:
    def cursor(self):
        return _FakeCursor()

    def commit(self):
        pass

    def close(self):
        pass


def _load_raw_worker(monkeypatch):
    fake = types.ModuleType("pycubrid")
    fake.connect = lambda **kwargs: _FakeConn()
    monkeypatch.setitem(sys.modules, "pycubrid", fake)
    spec = importlib.util.spec_from_file_location(
        "worker_raw_pycubrid_under_test", WORKERS / "worker_raw_pycubrid.py"
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)  # dataclasses looks the module up
    spec.loader.exec_module(module)
    return module


def test_raw_worker_throughput_uses_each_operations_own_window(monkeypatch):
    worker = _load_raw_worker(monkeypatch)
    duration_s = 0.2
    warmup_s = 0.2
    worker_input = worker.WorkerInput(
        dsn="cubrid://dba@localhost:33000/testdb",
        steps=[],
        concurrency=1,
        duration_s=duration_s,
        warmup_s=warmup_s,
        seed=1,
        setup_queries=[],
        teardown_queries=[],
        worker_config={"batch_size": 10},
    )

    output = worker.run_worker(worker_input)

    assert output["status"] == "ok"
    assert len(output["steps"]) == 6
    # Six operations, each with a warm-up and a measured window, take well over 6x the window.
    assert output["duration_s"] > 6 * duration_s
    for step in output["steps"]:
        assert step["ops"] > 0
        expected = step["ops"] / duration_s
        assert 0.7 * expected <= step["throughput_ops_s"] <= 1.3 * expected, step["name"]
