"""wait_for_cubrid.py: reject unusable durations and never sleep or retry past the deadline."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
wait_for_cubrid = cast(Any, importlib.import_module("wait_for_cubrid"))


class _Clock:
    """A monotonic clock that only advances when the script sleeps."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _install(monkeypatch: pytest.MonkeyPatch, failures: int | None) -> tuple[_Clock, list[float]]:
    """Fake pycubrid whose connect fails ``failures`` times (``None``: always) before succeeding."""
    clock = _Clock()
    attempts: list[float] = []
    closed: list[bool] = []

    def connect(**kwargs: object) -> SimpleNamespace:
        attempts.append(clock.now)
        if failures is None or len(attempts) <= failures:
            raise ConnectionRefusedError("broker not ready")
        cursor = SimpleNamespace(execute=lambda sql: None, fetchone=lambda: (1,))
        return SimpleNamespace(cursor=lambda: cursor, close=lambda: closed.append(True))

    fake = ModuleType("pycubrid")
    fake.connect = connect  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pycubrid", fake)
    monkeypatch.setattr(wait_for_cubrid.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(wait_for_cubrid.time, "sleep", clock.sleep)
    return clock, attempts


@pytest.mark.parametrize("option", ["--timeout", "--interval"])
@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "0", "-1", "soon"])
def test_invalid_durations_are_rejected_before_connecting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    option: str,
    value: str,
) -> None:
    _, attempts = _install(monkeypatch, failures=None)

    with pytest.raises(SystemExit) as exit_info:
        wait_for_cubrid.main([f"{option}={value}"])

    assert exit_info.value.code == 2
    assert option in capsys.readouterr().err
    assert attempts == []


def test_retry_sleep_is_capped_by_the_remaining_deadline(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # A one-second timeout with a sixty-second interval must not wait sixty seconds.
    clock, attempts = _install(monkeypatch, failures=None)

    assert wait_for_cubrid.main(["--timeout", "1", "--interval", "60"]) == 1

    assert attempts == [0.0]
    assert clock.sleeps == [1.0]
    assert clock.now == 1.0
    assert "broker not ready" in capsys.readouterr().err


def test_no_attempt_starts_at_or_after_the_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    clock, attempts = _install(monkeypatch, failures=None)

    assert wait_for_cubrid.main(["--timeout", "10", "--interval", "3"]) == 1

    assert attempts == [0.0, 3.0, 6.0, 9.0]
    assert clock.sleeps == [3.0, 3.0, 3.0, 1.0]
    assert clock.now == 10.0


def test_success_after_a_failed_attempt_returns_zero(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    clock, attempts = _install(monkeypatch, failures=1)

    assert wait_for_cubrid.main(["--timeout", "180", "--interval", "3"]) == 0

    assert attempts == [0.0, 3.0]
    assert clock.sleeps == [3.0]
    assert "CUBRID ready" in capsys.readouterr().out
