from __future__ import annotations

import importlib
import json
import sys
from typing import Any, cast

import pytest

pdb = cast(Any, importlib.import_module("scripts.phase_decomposed_bench"))


class _ConnectionMustNotOpen:
    def __init__(self, **_: object) -> None:
        raise AssertionError("connection opened for invalid arguments")


class _FakeConnection:
    def __init__(self, **_: object) -> None:
        self.autocommit = True

    def close(self) -> None:
        return None


@pytest.mark.parametrize(
    ("extra_args", "option"),
    [
        (["--iterations", "0"], "--iterations"),
        (["--iterations", "-1"], "--iterations"),
        (["--warmup", "-1"], "--warmup"),
        (["--row-count", "0"], "--row-count"),
    ],
)
def test_invalid_arguments_exit_before_connecting(
    monkeypatch, tmp_path, capsys, extra_args, option
):
    output = tmp_path / "out" / "p.json"
    monkeypatch.setattr(pdb, "Connection", _ConnectionMustNotOpen)
    monkeypatch.setattr(
        sys, "argv", ["phase_decomposed_bench.py", "--output", str(output), *extra_args]
    )

    with pytest.raises(SystemExit) as exit_info:
        pdb.main()

    assert exit_info.value.code == 2
    assert option in capsys.readouterr().err
    assert not output.parent.exists()


def test_output_parent_directory_is_created(monkeypatch, tmp_path):
    output = tmp_path / "a" / "b" / "p.json"
    stats = {
        "mean_ms": 1.0,
        "stdev_ms": 0.0,
        "p50_ms": 1.0,
        "p95_ms": 1.0,
        "p99_ms": 1.0,
        "cv_pct": 0.0,
        "min_ms": 1.0,
        "max_ms": 1.0,
        "count": 1,
    }
    monkeypatch.setattr(pdb, "Connection", _FakeConnection)
    monkeypatch.setattr(pdb, "bench_connect", lambda *a, **k: {"connect": stats})
    monkeypatch.setattr(pdb, "setup_table", lambda *_a, **_k: None)
    monkeypatch.setattr(pdb, "teardown_table", lambda *_a, **_k: None)
    for name in ("insert", "select_pk", "select_full", "update", "delete"):
        monkeypatch.setattr(pdb, f"bench_{name}", lambda *_a, _n=name, **_k: {_n: stats})
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "phase_decomposed_bench.py",
            "--output",
            str(output),
            "--iterations",
            "1",
            "--warmup",
            "0",
        ],
    )

    pdb.main()

    assert json.loads(output.read_text())["metadata"]["iterations"] == 1
