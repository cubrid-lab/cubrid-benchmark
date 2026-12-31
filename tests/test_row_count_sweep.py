from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any, cast
from unittest.mock import MagicMock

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
    monkeypatch.setattr(sweep, "setup_table", lambda _conn, _rows, on_table_created=None: None)
    monkeypatch.setattr(sweep, "teardown_table", lambda _conn: None)
    monkeypatch.setattr(sweep, "bench_select_fetch", _fake_measurement)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--output", str(output), *extra_args])

    sweep.main()

    written = json.loads(output.read_text())
    assert list(written["sweep"]) == expected_sizes


def _mock_connection():
    conn = MagicMock()
    cur = MagicMock()
    conn.cursor.return_value = cur
    return conn, cur


def test_setup_table_closes_cursor_on_insert_failure():
    conn, cur = _mock_connection()
    cur.execute.side_effect = [None, None, RuntimeError("insert failed")]

    with pytest.raises(RuntimeError, match="insert failed"):
        sweep.setup_table(conn, 10)

    cur.close.assert_called_once()


def test_setup_table_closes_cursor_on_commit_failure():
    conn, cur = _mock_connection()
    conn.commit.side_effect = [None, RuntimeError("commit failed")]

    with pytest.raises(RuntimeError, match="commit failed"):
        sweep.setup_table(conn, 2)

    cur.close.assert_called_once()


def test_teardown_closes_cursor_on_drop_failure():
    conn, cur = _mock_connection()
    cur.execute.side_effect = RuntimeError("drop failed")

    with pytest.raises(RuntimeError, match="drop failed"):
        sweep.teardown_table(conn)

    cur.close.assert_called_once()


def test_teardown_closes_cursor_on_commit_failure():
    conn, cur = _mock_connection()
    conn.commit.side_effect = RuntimeError("commit failed")

    with pytest.raises(RuntimeError, match="commit failed"):
        sweep.teardown_table(conn)

    cur.close.assert_called_once()


def test_bench_closes_cursor_on_execute_failure():
    conn, cur = _mock_connection()
    cur.execute.side_effect = RuntimeError("execute failed")

    with pytest.raises(RuntimeError, match="execute failed"):
        sweep.bench_select_fetch(conn, 100, 1, 0)

    cur.close.assert_called()


def test_bench_closes_cursor_on_fetchall_failure():
    conn, cur = _mock_connection()
    cur.fetchall.side_effect = RuntimeError("fetch failed")

    with pytest.raises(RuntimeError, match="fetch failed"):
        sweep.bench_select_fetch(conn, 100, 1, 0)

    cur.close.assert_called()


def test_bench_closes_cursor_on_assertion_failure():
    conn, cur = _mock_connection()
    cur.fetchall.return_value = []

    with pytest.raises(AssertionError, match="Expected 100 rows"):
        sweep.bench_select_fetch(conn, 100, 1, 0)

    cur.close.assert_called()


def test_cursor_close_failure_preserves_operation_error(capsys):
    conn, cur = _mock_connection()
    cur.execute.side_effect = RuntimeError("primary op error")
    cur.close.side_effect = RuntimeError("cursor close error")

    with pytest.raises(RuntimeError, match="primary op error"):
        sweep.bench_select_fetch(conn, 100, 1, 0)

    assert "cursor close error" in capsys.readouterr().out


def test_main_closes_connection_on_setup_failure(monkeypatch):
    conn = MagicMock()
    teardown = MagicMock()
    monkeypatch.setattr(sweep, "Connection", MagicMock(return_value=conn))
    monkeypatch.setattr(sweep, "setup_table", MagicMock(side_effect=RuntimeError("setup failed")))
    monkeypatch.setattr(sweep, "teardown_table", teardown)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--max-rows", "100"])

    with pytest.raises(RuntimeError, match="setup failed"):
        sweep.main()

    teardown.assert_not_called()
    conn.close.assert_called_once()


def test_main_calls_teardown_before_close(monkeypatch):
    calls = []
    conn = MagicMock()
    conn.close.side_effect = lambda: calls.append("close")
    teardown = MagicMock(side_effect=lambda _conn: calls.append("teardown"))
    monkeypatch.setattr(sweep, "Connection", MagicMock(return_value=conn))
    monkeypatch.setattr(sweep, "setup_table", MagicMock())
    monkeypatch.setattr(
        sweep, "bench_select_fetch", MagicMock(side_effect=RuntimeError("bench failed"))
    )
    monkeypatch.setattr(sweep, "teardown_table", teardown)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--max-rows", "100"])

    with pytest.raises(RuntimeError, match="bench failed"):
        sweep.main()

    teardown.assert_called_once_with(conn)
    assert calls == ["teardown", "close"]


def test_main_reraises_original_error_when_cleanup_also_fails(monkeypatch, capsys):
    conn = MagicMock()
    original = RuntimeError("original error")
    teardown = MagicMock(side_effect=RuntimeError("cleanup error"))
    monkeypatch.setattr(sweep, "Connection", MagicMock(return_value=conn))
    monkeypatch.setattr(sweep, "setup_table", MagicMock())
    monkeypatch.setattr(sweep, "bench_select_fetch", MagicMock(side_effect=original))
    monkeypatch.setattr(sweep, "teardown_table", teardown)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--max-rows", "100"])

    with pytest.raises(RuntimeError) as exc_info:
        sweep.main()

    assert exc_info.value is original
    assert "cleanup error" in capsys.readouterr().out
    teardown.assert_called_once_with(conn)
    conn.close.assert_called_once()


def test_no_teardown_if_connection_fails(monkeypatch):
    teardown = MagicMock()
    monkeypatch.setattr(
        sweep, "Connection", MagicMock(side_effect=RuntimeError("connection failed"))
    )
    monkeypatch.setattr(sweep, "teardown_table", teardown)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--max-rows", "100"])

    with pytest.raises(RuntimeError, match="connection failed"):
        sweep.main()

    teardown.assert_not_called()


def test_main_no_teardown_when_create_fails(monkeypatch):
    conn, cur = _mock_connection()
    cur.execute.side_effect = [None, RuntimeError("create boom")]
    teardown = MagicMock()
    monkeypatch.setattr(sweep, "Connection", MagicMock(return_value=conn))
    monkeypatch.setattr(sweep, "teardown_table", teardown)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--max-rows", "100"])

    with pytest.raises(RuntimeError, match="create boom"):
        sweep.main()

    teardown.assert_not_called()
    conn.close.assert_called_once()


def test_main_tears_down_when_insert_fails_after_create(monkeypatch):
    conn, cur = _mock_connection()
    cur.execute.side_effect = [None, None, RuntimeError("insert boom")]
    teardown = MagicMock()
    monkeypatch.setattr(sweep, "Connection", MagicMock(return_value=conn))
    monkeypatch.setattr(sweep, "teardown_table", teardown)
    monkeypatch.setattr(sys, "argv", ["row_count_sweep.py", "--max-rows", "100"])

    with pytest.raises(RuntimeError, match="insert boom"):
        sweep.main()

    teardown.assert_called_once_with(conn)
    conn.close.assert_called_once()


def test_main_cleanup_only_failure_writes_no_output(monkeypatch, tmp_path):
    output = tmp_path / "should_not_exist.json"
    conn = MagicMock()
    monkeypatch.setattr(sweep, "Connection", MagicMock(return_value=conn))
    monkeypatch.setattr(sweep, "setup_table", MagicMock())
    monkeypatch.setattr(sweep, "bench_select_fetch", _fake_measurement)
    monkeypatch.setattr(
        sweep, "teardown_table", MagicMock(side_effect=RuntimeError("teardown boom"))
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "row_count_sweep.py",
            "--iterations",
            "1",
            "--warmup",
            "0",
            "--max-rows",
            "100",
            "--output",
            str(output),
        ],
    )

    with pytest.raises(RuntimeError, match="Cleanup failed: teardown boom"):
        sweep.main()

    assert not output.exists()
    conn.close.assert_called_once()


def test_main_creates_missing_output_folder(monkeypatch, tmp_path):
    output = tmp_path / "runs" / "r1" / "raw" / "sweep.json"
    monkeypatch.setattr(sweep, "Connection", MagicMock(return_value=MagicMock()))
    monkeypatch.setattr(sweep, "setup_table", MagicMock())
    monkeypatch.setattr(sweep, "bench_select_fetch", _fake_measurement)
    monkeypatch.setattr(sweep, "teardown_table", MagicMock())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "row_count_sweep.py",
            "--iterations",
            "1",
            "--warmup",
            "0",
            "--max-rows",
            "100",
            "--output",
            str(output),
        ],
    )

    sweep.main()

    assert json.loads(output.read_text())["metadata"]["iterations"] == 1


def test_main_stops_before_connecting_when_output_folder_cannot_be_created(
    monkeypatch, tmp_path, capsys
):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder")
    connection = MagicMock()
    monkeypatch.setattr(sweep, "Connection", connection)
    monkeypatch.setattr(
        sys, "argv", ["row_count_sweep.py", "--output", str(blocker / "sub" / "sweep.json")]
    )

    with pytest.raises(SystemExit) as exit_info:
        sweep.main()

    assert exit_info.value.code == 2
    assert "cannot create output folder" in capsys.readouterr().err
    connection.assert_not_called()
