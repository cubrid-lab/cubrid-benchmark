from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any, cast

import pytest

sweep = cast(Any, importlib.import_module("scripts.row_count_sweep"))


class _ConnectionMustNotOpen:
    def __init__(self, **_: object) -> None:
        raise AssertionError("connection opened for invalid arguments")


class _FakeConnection:
    def __init__(self, **_: object) -> None:
        self.autocommit = True

    def close(self) -> None:
        return None


def _fake_measurement(_conn: object, _rows: int, _iterations: int, _warmup: int) -> dict[str, Any]:
    return {
        "execute": {"mean_ms": 1.0},
        "fetch": {"mean_ms": 1.0},
        "total": {"mean_ms": 2.0},
    }


@pytest.mark.parametrize(
    ("extra_args", "option"),
    [
        (["--iterations", "0"], "--iterations"),
        (["--iterations", "-1"], "--iterations"),
        (["--warmup", "-1"], "--warmup"),
        (["--max-rows", "99"], "--max-rows"),
    ],
)
def test_invalid_arguments_exit_before_connecting(
    monkeypatch, tmp_path, capsys, extra_args, option
):
    output = tmp_path / "sweep.json"
    monkeypatch.setattr(sweep, "Connection", _ConnectionMustNotOpen)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--output", str(output), *extra_args])

    with pytest.raises(SystemExit) as exit_info:
        sweep.main()

    assert exit_info.value.code == 2
    assert option in capsys.readouterr().err
    assert not Path(output).exists()


@pytest.mark.parametrize(
    ("extra_args", "expected_sizes"),
    [
        (["--iterations", "1", "--warmup", "0", "--max-rows", "100"], ["100"]),
        (["--max-rows", "499"], ["100"]),
        (["--max-rows", "500"], ["100", "500"]),
        ([], ["100", "500", "1000", "5000", "10000"]),
    ],
)
def test_valid_arguments_select_expected_row_counts(
    monkeypatch, tmp_path, extra_args, expected_sizes
):
    output = tmp_path / "sweep.json"
    monkeypatch.setattr(sweep, "Connection", _FakeConnection)
    monkeypatch.setattr(sweep, "setup_table", lambda _conn, _rows: None)
    monkeypatch.setattr(sweep, "teardown_table", lambda _conn: None)
    monkeypatch.setattr(sweep, "bench_select_fetch", _fake_measurement)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--output", str(output), *extra_args])

    sweep.main()

    written = json.loads(output.read_text())
    assert list(written["sweep"]) == expected_sizes
