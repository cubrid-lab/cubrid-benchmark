from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from generate_manifest import build_manifest  # noqa: E402


def _write_result(path: Path, **extra: str) -> None:
    payload = {
        "scenario": "insert",
        "python": "3.11",
        "driver": "pycubrid",
        "driver_version": "1.0.0",
        **extra,
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_duplicate_cell_id_rejected_without_expectations(tmp_path: Path) -> None:
    _write_result(tmp_path / "a.json", cell_id="py311-main")
    _write_result(tmp_path / "b.json", cell_id="py311-main")
    with pytest.raises(ValueError, match="duplicated cell_id"):
        build_manifest(tmp_path)


def test_legacy_results_without_cell_id_still_allowed(tmp_path: Path) -> None:
    _write_result(tmp_path / "a.json")
    _write_result(tmp_path / "b.json", driver_version="1.1.0")
    manifest = build_manifest(tmp_path)
    assert len(manifest["matrix"]) == 2


def test_invalid_json_names_the_damaged_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from generate_manifest import main

    _write_result(tmp_path / "good.json")
    damaged = tmp_path / "damaged.json"
    damaged.write_text("{not valid json", encoding="utf-8")

    assert main(["--results-dir", str(tmp_path)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1 and lines[0].startswith("::error::")
    assert str(damaged) in lines[0]
    assert "Invalid JSON" in lines[0]
    assert not (tmp_path / "manifest.json").exists()


def test_invalid_utf8_names_the_damaged_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from generate_manifest import main

    _write_result(tmp_path / "good.json")
    damaged = tmp_path / "damaged.json"
    damaged.write_bytes(b"\xff\xfe{")

    assert main(["--results-dir", str(tmp_path)]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1 and lines[0].startswith("::error::")
    assert str(damaged) in lines[0]
    assert not (tmp_path / "manifest.json").exists()
