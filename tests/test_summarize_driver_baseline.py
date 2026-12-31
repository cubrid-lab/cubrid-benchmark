"""Regression verdicts of summarize_driver_baseline.py on synthetic trial files."""

from __future__ import annotations

import importlib
import json
import re
import sys
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
summarize = cast(Any, importlib.import_module("summarize_driver_baseline"))

NS_PER_MS = 1_000_000
CASES: dict[str, tuple[list[float], list[float]]] = {
    # key: (main values in ms, 1.10.0 values in ms)
    "select_pk": (
        [120, 121, 122, 123, 124, 125, 126, 127, 128, 129],
        [100, 101, 102, 103, 104, 105, 106, 107, 108, 109],
    ),
    "insert_commit": (
        [100, 105, 110, 115, 120, 125, 130, 135, 140, 145],
        [90, 95, 100, 105, 110, 115, 120, 125, 130, 135],
    ),
    "update_commit": ([105] * 10, [100] * 10),
    "delete_commit": (
        [100, 101, 102, 103, 104, 105, 106, 107, 108, 109],
        [120, 121, 122, 123, 124, 125, 126, 127, 128, 129],
    ),
}


def _trial(label: str, *, qps: float) -> dict[str, Any]:
    results = {
        key: {"samples_ns": [v * NS_PER_MS for v in main_values]}
        if label == summarize.MAIN
        else {"samples_ns": [v * NS_PER_MS for v in rel_values]}
        for key, (main_values, rel_values) in CASES.items()
    }
    q = 100
    round_wall_ns = int(q / qps * 1e9)
    return {
        "metadata": {
            "label": label,
            "driver": {"version": "1.0.0"},
            "environment": {"timestamp_utc": "2026-04-01T00:00:00Z", "loadavg_at_start": [1.0]},
            "elapsed_s": 1.0,
            "ru_maxrss_kb": 1000,
            "quick": False,
        },
        "results": results,
        "concurrency": [
            {
                "mode": "sync-threads",
                "concurrency": 8,
                "queries_per_round": q,
                "round_wall": {"samples_ns": [round_wall_ns]},
                "query_latency": {"stats": {"median_ms": 1.0, "p95_ms": 1.5}},
            }
        ],
        "memory": {},
    }


def _run(run_dir: Path, *, main_qps: float, rel_qps: float) -> tuple[dict[str, Any], str]:
    raw = run_dir / "raw"
    raw.mkdir(parents=True)
    for label, qps in ((summarize.MAIN, main_qps), (summarize.REL, rel_qps)):
        (raw / f"{label}_t1.json").write_text(
            json.dumps(_trial(label, qps=qps)) + "\n", encoding="utf-8"
        )
    old_argv = sys.argv
    sys.argv = ["summarize_driver_baseline.py", str(run_dir)]
    try:
        summarize.main()
    finally:
        sys.argv = old_argv
    summary = json.loads((run_dir / "derived" / "summary.json").read_text(encoding="utf-8"))
    markdown = (run_dir / "derived" / "summary.md").read_text(encoding="utf-8")
    return summary, markdown


VERDICT = re.compile(r"\|\s*(REGRESSION|no regression|no change|faster)\s*\|\s*$")


def _verdict_line(markdown: str, label: str) -> str:
    return next(line for line in markdown.splitlines() if label in line and VERDICT.search(line))


def test_regression_rule_and_reversed_concurrency_direction(tmp_path: Path) -> None:
    # Main is slower in throughput for the concurrency case (reversed direction).
    summary, markdown = _run(tmp_path / "run", main_qps=8000.0, rel_qps=10000.0)
    cmp_ = summary["comparisons"]["main_vs_1.10.0"]

    assert cmp_["select_pk"]["regression"] is True
    assert "REGRESSION" in _verdict_line(markdown, "SELECT by PK (execute + fetchone)")

    assert cmp_["insert_commit"]["regression"] is False
    assert "REGRESSION" not in _verdict_line(markdown, "INSERT 1 row + commit")

    assert cmp_["update_commit"]["regression"] is False
    assert "REGRESSION" not in _verdict_line(markdown, "UPDATE 1 row + commit")

    assert cmp_["delete_commit"]["regression"] is False
    assert cmp_["delete_commit"]["improvement"] is True
    assert "faster" in _verdict_line(markdown, "DELETE 1 row + commit")

    assert cmp_["conc_sync-threads_8"]["regression"] is True
    assert "REGRESSION" in _verdict_line(markdown, "conc_sync-threads_8")


def test_faster_concurrency_case_is_not_a_regression(tmp_path: Path) -> None:
    summary, markdown = _run(tmp_path / "run", main_qps=12000.0, rel_qps=10000.0)

    assert summary["comparisons"]["main_vs_1.10.0"]["conc_sync-threads_8"]["regression"] is False
    assert "REGRESSION" not in _verdict_line(markdown, "conc_sync-threads_8")
