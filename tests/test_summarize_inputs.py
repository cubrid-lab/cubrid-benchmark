"""The summarize_* scripts must fail loudly on a run dir with no compare results."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
NAMES = ["summarize_prepared_batch.py", "summarize_executemany_overhead.py"]


def run(name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args], capture_output=True, text=True
    )


@pytest.mark.parametrize("name", NAMES)
def test_missing_run_dir_fails_and_writes_nothing(name: str, tmp_path: Path) -> None:
    run_dir = tmp_path / "nope"
    r = run(name, str(run_dir))
    assert r.returncode != 0
    assert "raw" in r.stderr
    assert not (run_dir / "derived").exists()


@pytest.mark.parametrize("name", NAMES)
def test_empty_raw_fails_and_writes_nothing(name: str, tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    r = run(name, str(tmp_path))
    assert r.returncode != 0
    assert "raw" in r.stderr
    assert not (tmp_path / "derived").exists()


@pytest.mark.parametrize("name", NAMES)
def test_no_argument_prints_usage_and_exits_2(name: str) -> None:
    r = run(name)
    assert r.returncode == 2
    assert "Usage" in r.stderr
