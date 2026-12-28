"""official_driver_comparison.py reports a comparison only when both drivers were measured."""

from __future__ import annotations

import copy
import importlib
import json
import sys
from pathlib import Path
from typing import Any, Callable, cast

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

odc = cast(Any, importlib.import_module("official_driver_comparison"))

COMMIT = "c" * 40
FOUND: dict[str, dict[str, Any]] = {
    "pycubrid": {
        "module": "/venv-a/pycubrid/__init__.py",
        "version": "1.18.0",
        "metadata_version": "1.18.0",
        "commit": None,
        "direct_url": False,
        "python": "CPython 3.12.3",
        "server_build": "11.4.7.1995",
    },
    "cubriddb": {
        "module": "/venv-b/CUBRIDdb/__init__.py",
        "metadata_version": "11.3.0.1",
        "extension_sha256": "e" * 64,
        "build": {
            "ref": "v11.3.0.51",
            "commit": COMMIT,
            "cci_commit": "d" * 40,
            "compiler": "cc 13.3.0",
            "extension_sha256": "e" * 64,
        },
        "python": "CPython 3.12.3",
        "server_build": "11.4.7.1995",
    },
}


def _trial(side: str, number: int, prepared: bool) -> dict[str, Any]:
    ns = (2_000_000 if side == "pycubrid" else 1_000_000) + number * 1000
    cases = [*odc.CASES, *(odc.PREPARED if prepared and side == "pycubrid" else ())]
    return {
        "metadata": {
            "label": side,
            "trial": number,
            "quick": False,
            "driver": {
                "driver": "pycubrid" if side == "pycubrid" else "CUBRIDdb",
                "module_path": FOUND[side]["module"],
            },
            "server": {"host": "localhost", "port": 33000, "db": "testdb"},
            "seed_rows": 10_000,
            "cases": "all",
            "transaction_mode": "autocommit=False",
            "environment": {
                "python": "CPython 3.12.3",
                "cpu": "cpu",
                "cpu_count": 4,
                "kernel": "6.0",
                "os": "Linux",
                "loadavg_at_start": [0.5, 0.5, 0.5],
            },
            "ru_maxrss_kb": 40_960,
        },
        "results": {case: {"samples_ns": [ns, ns + 10, ns + 20]} for case in cases},
        "concurrency": [
            {
                "mode": "sync-threads",
                "concurrency": workers,
                "queries_per_round": 200 * workers,
                "round_wall": {"samples_ns": [ns * 100, ns * 101]},
                "query_latency": {"stats": {"median_ms": 0.5, "p95_ms": 0.9}},
            }
            for workers in odc.WORKERS
        ],
        "memory": {},
    }


Change = Callable[[dict[str, dict[str, Any]]], None]


def _run(tmp_path: Path, change: Change | None = None, prepared: bool = False) -> Path:
    raw = tmp_path / "run" / "raw"
    raw.mkdir(parents=True)
    files: dict[str, dict[str, Any]] = {
        f"{side}_t{n}.json": _trial(side, n, prepared) for side in odc.SIDES for n in (1, 2, 3)
    }
    files["drivers.json"] = {
        "found": copy.deepcopy(FOUND),
        "trials": 3,
        "prepared_batch": prepared,
        "expected": {"pycubrid": "1.18.0", "cubriddb": COMMIT},
    }
    if change:
        change(files)
    for name, payload in files.items():
        (raw / name).write_text(json.dumps(payload), encoding="utf-8")
    return raw.parent


def _report(run_dir: Path) -> dict[str, Any]:
    return json.loads((run_dir / "derived" / "comparison.json").read_text(encoding="utf-8"))


def test_complete_run_reports_time_ratios_and_exclusions(tmp_path: Path) -> None:
    run_dir = _run(tmp_path, prepared=True)
    assert odc.main(["report", str(run_dir)]) == 0
    report = _report(run_dir)
    assert report["status"] == "measured"
    assert set(report["cases"]) == set(odc.CASES)
    pair = report["cases"]["select_pk"]
    assert pair["time_ratio"] == pytest.approx(2.0, rel=0.01)
    assert pair["trial_medians_overlap"] is False
    assert report["concurrency"]["8"]["throughput_ratio"] == pytest.approx(0.5, rel=0.01)
    assert {e["case"] for e in report["excluded"]} >= {"asyncio", "Python heap peak"}
    assert len(report["raw_sha256"]) == 7
    text = (run_dir / "derived" / "comparison.md").read_text(encoding="utf-8")
    assert COMMIT in text and "11.4.7.1995" in text and "## Not compared" in text


def test_prepared_batch_is_a_separate_table(tmp_path: Path) -> None:
    run_dir = _run(tmp_path, prepared=True)
    odc.main(["report", str(run_dir)])
    report = _report(run_dir)
    assert not set(report["cases"]) & set(report["prepared_batch"])
    assert set(report["prepared_batch"]) == set(odc.PREPARED)

    plain = _run(tmp_path / "plain")
    odc.main(["report", str(plain)])
    assert _report(plain)["prepared_batch"] == {}
    assert "prepared=True" not in (plain / "derived" / "comparison.md").read_text(encoding="utf-8")


def _set(name: str, *keys: str, value: Any) -> Change:
    def change(files: dict[str, dict[str, Any]]) -> None:
        target = files[name]
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value

    return change


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda f: f.pop("cubriddb_t2.json"), "cubriddb: trials [1, 3]"),
        (
            lambda f: [f.pop(f"cubriddb_t{n}.json") for n in (1, 2, 3)],
            "cubriddb: trials [], expected 1 to 3",
        ),
        (lambda f: f["cubriddb_t1.json"]["results"].pop("fetchall_10000"), "fetchall_10000"),
        (_set("pycubrid_t1.json", "results", "select_pk", "samples_ns", value=[]), "select_pk"),
        (_set("cubriddb_t1.json", "concurrency", value=[]), "workers"),
        (_set("cubriddb_t1.json", "metadata", "quick", value=True), "--quick"),
        (
            _set("cubriddb_t1.json", "metadata", "driver", "driver", value="pycubrid"),
            "measured pycubrid",
        ),
        (
            _set("cubriddb_t1.json", "metadata", "driver", "module_path", value="/other"),
            "different driver files",
        ),
        (
            _set("cubriddb_t1.json", "metadata", "environment", "python", value="CPython 3.13.0"),
            "one Python",
        ),
        (_set("cubriddb_t1.json", "metadata", "server", "port", value=1), "one server"),
        (_set("cubriddb_t1.json", "metadata", "seed_rows", value=10), "one seed rows"),
        (
            _set("cubriddb_t1.json", "metadata", "transaction_mode", value="autocommit"),
            "one transaction policy",
        ),
        (_set("drivers.json", "trials", value=1), "at least 3"),
        (_set("drivers.json", "expected", "pycubrid", value="1.17.0"), "expected 1.17.0"),
        (
            _set("drivers.json", "found", "cubriddb", "server_build", value="10.2"),
            "one server_build",
        ),
    ],
)
def test_incomplete_or_unlike_runs_are_not_measured(
    tmp_path: Path, change: Change, reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    run_dir = _run(tmp_path, change)
    assert odc.main(["report", str(run_dir)]) == 1
    report = _report(run_dir)
    assert report["status"] == "not_measured"
    assert any(reason in problem for problem in report["problems"]), report["problems"]
    assert "cases" not in report
    text = (run_dir / "derived" / "comparison.md").read_text(encoding="utf-8")
    assert "not measured" in text and "ratio" not in text
    assert "NOT MEASURED" in capsys.readouterr().err


def test_truncated_trial_is_not_measured(tmp_path: Path) -> None:
    run_dir = _run(tmp_path)
    (run_dir / "raw" / "cubriddb_t1.json").write_text("{", encoding="utf-8")
    assert odc.main(["report", str(run_dir)]) == 1
    assert _report(run_dir)["problems"] == ["cubriddb_t1.json is not valid JSON"]


@pytest.mark.parametrize(
    ("side", "change", "expected", "reason"),
    [
        ("cubriddb", {"build": None}, "1.18.0", "no cubriddb-build.json"),
        ("cubriddb", {"extension_sha256": "f" * 64}, "1.18.0", "not the one the build recorded"),
        ("pycubrid", {"direct_url": True}, "1.18.0", "not installed from the package index"),
        ("pycubrid", {"commit": "a" * 40}, "b" * 40, "expected commit"),
        ("pycubrid", {"metadata_version": "1.17.0"}, "1.18.0", "is not the installed"),
    ],
)
def test_unverified_drivers_are_refused(
    side: str, change: dict[str, Any], expected: str, reason: str
) -> None:
    found = copy.deepcopy(FOUND)
    found[side].update(change)
    problems = odc.identity_problems(found, expected, COMMIT)
    assert any(reason in problem for problem in problems), problems


def test_source_build_is_accepted_by_its_commit() -> None:
    found = copy.deepcopy(FOUND)
    found["pycubrid"].update(commit="a" * 40, direct_url=True)
    assert odc.identity_problems(found, "a" * 40, COMMIT) == []


def _run_args(tmp_path: Path, *extra: str) -> list[str]:
    missing = str(tmp_path / "no-python")
    return [
        "run",
        "--pycubrid-python",
        missing,
        "--pycubrid",
        "1.18.0",
        "--cubriddb-python",
        missing,
        "--cubriddb-commit",
        COMMIT,
        "--cubrid-container",
        "none",
        "--out-dir",
        str(tmp_path / "out"),
        *extra,
    ]


def test_missing_driver_leaves_no_run_behind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert odc.main(_run_args(tmp_path)) == 1
    assert "could not run" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_missing_official_driver_is_not_a_pycubrid_only_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def probe(python: str, side: str, server: object) -> dict[str, Any]:
        if side == "cubriddb":
            raise odc.NotMeasured(["cubriddb: the driver could not be loaded"])
        return FOUND[side]

    monkeypatch.setattr(odc, "probe", probe)
    assert odc.main(_run_args(tmp_path)) == 1
    assert "cubriddb: the driver could not be loaded" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_existing_run_folder_is_never_reused(tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    assert odc.main(_run_args(tmp_path)) == 2


def test_failed_trial_still_drops_the_tables_and_reports_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    class Done:
        returncode = 1

    monkeypatch.setattr(odc, "probe", lambda python, side, server: copy.deepcopy(FOUND[side]))
    monkeypatch.setattr(odc, "container_image", lambda name: "cubrid/cubrid:11.4")
    monkeypatch.setattr(odc, "_write_run_yaml", lambda *a: None)
    monkeypatch.setattr(
        odc.subprocess, "run", lambda command, **kw: (calls.append(command), Done())[1]
    )
    assert odc.main(_run_args(tmp_path)) == 1
    assert len(calls) == 2 and calls[-1][-1] == "--drop-tables"
    assert _report(tmp_path / "out")["status"] == "not_measured"
