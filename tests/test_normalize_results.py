from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "normalize_results.py"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("[]", "JSON object"),
        ("null", "JSON object"),
        ("{broken", "invalid JSON"),
    ],
)
def test_invalid_stdin_exits_2_without_traceback(raw: str, expected: str) -> None:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=raw,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert expected in proc.stderr
    assert "Traceback" not in proc.stderr


@pytest.mark.parametrize("raw, expected", [("[]", "JSON object"), ("{broken", "invalid JSON")])
def test_invalid_file_exits_2_without_traceback(tmp_path: Path, raw: str, expected: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(raw, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(path)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert expected in proc.stderr
    assert "Traceback" not in proc.stderr
