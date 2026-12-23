"""Offline tests for the PR comment renderer: only real comparison evidence gets a verdict."""

from __future__ import annotations

import copy
import importlib
import io
import json
import sys
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

pr_comment = cast(Any, importlib.import_module("pr_comment"))

# Shaped like compare_runs.py output for a comparable pair of runs.
COMPARABLE: dict[str, Any] = {
    "provenance": {
        "baseline_run_id": "2026-10-01_baseline",
        "candidate_run_id": "2026-10-02_candidate",
        "comparable_group": "ci-ubuntu-cubrid114",
    },
    "thresholds": {"alert_regression_percent": 5.0, "fail_regression_percent": 10.0},
    "summary": {
        "total_operations": 2,
        "improved": 1,
        "neutral": 0,
        "alert_regressions": 1,
        "fail_regressions": 0,
        "overall_status": "alert",
        "exit_code": 1,
    },
    "operations": [
        {
            "name": "insert",
            "unit": "ops/sec",
            "baseline": 100.0,
            "candidate": 110.0,
            "absolute_delta": 10.0,
            "percent_change": 10.0,
            "status": "improved",
        },
        {
            "name": "select",
            "unit": "ops/sec",
            "baseline": 200.0,
            "candidate": 186.0,
            "absolute_delta": -14.0,
            "percent_change": -7.0,
            "status": "alert",
        },
    ],
}

# Shaped like compare_runs.py output when the runs cannot be compared.
NOT_COMPARABLE: dict[str, Any] = {
    "provenance": {
        "candidate_run_id": "2026-10-02_candidate",
        "candidate_comparable_group": "ci-ubuntu-cubrid114",
        "baseline_run_id": None,
    },
    "summary": {
        "overall_status": "not_comparable",
        "exit_code": 3,
        "reasons": ["no baseline with the same comparison identity"],
    },
    "operations": [],
}


def _with(base: dict[str, Any], path: tuple[str, ...], value: object) -> dict[str, Any]:
    report = copy.deepcopy(base)
    target = report
    for key in path[:-1]:
        target = target[key]
    if value is _DELETE:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return report


_DELETE = object()


def _run(monkeypatch: pytest.MonkeyPatch, stdin_text: str) -> int:
    monkeypatch.setattr(sys, "argv", ["pr_comment.py"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_text))
    return pr_comment.main()


@pytest.mark.parametrize(
    ("report", "message"),
    [
        ({}, "no summary"),
        (_with(COMPARABLE, ("summary",), _DELETE), "no summary"),
        (_with(COMPARABLE, ("summary", "overall_status"), _DELETE), "overall_status is missing"),
        (_with(COMPARABLE, ("summary", "overall_status"), "ok"), "not one of"),
        (_with(COMPARABLE, ("summary",), "pass"), "Invalid compare report structure"),
        ([], "must be a JSON object"),
    ],
)
def test_incomplete_report_exits_1_without_a_verdict(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    report: object,
    message: str,
) -> None:
    assert _run(monkeypatch, json.dumps(report)) == 1

    captured = capsys.readouterr()
    assert message in captured.err
    assert captured.out == ""


@pytest.mark.parametrize(
    ("report", "message"),
    [
        (_with(COMPARABLE, ("operations",), []), "no operations"),
        (_with(COMPARABLE, ("operations",), _DELETE), "no operations"),
        (_with(COMPARABLE, ("summary", "total_operations"), 5), "total_operations is 5"),
        (_with(COMPARABLE, ("summary", "improved"), _DELETE), "summary.improved"),
        (_with(COMPARABLE, ("operations", 0), "insert"), "operations[0] is not an object"),
        (_with(COMPARABLE, ("operations", 1, "status"), "slower"), "unrecognized status"),
        (_with(COMPARABLE, ("operations", 1, "baseline"), "200"), "baseline must be a finite"),
        (_with(COMPARABLE, ("operations", 1, "name"), ""), "name must be a non-empty"),
    ],
)
def test_comparable_report_without_operation_evidence_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    report: dict[str, Any],
    message: str,
) -> None:
    assert _run(monkeypatch, json.dumps(report)) == 1

    captured = capsys.readouterr()
    assert message in captured.err
    assert "Overall status" not in captured.out


def test_non_finite_operation_value_is_rejected(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    text = json.dumps(COMPARABLE).replace('"percent_change": -7.0', '"percent_change": NaN')

    assert _run(monkeypatch, text) == 1
    assert "percent_change must be a finite" in capsys.readouterr().err


@pytest.mark.parametrize("status", ["pass", "alert", "fail"])
def test_valid_comparable_report_renders_its_status_and_operations(status: str) -> None:
    report = _with(COMPARABLE, ("summary", "overall_status"), status)

    comment = pr_comment._render_comment(report)

    assert f"Overall status: **{status}**" in comment
    assert "1/2 operations improved, 1 regressions detected." in comment
    assert "| ✅ Improved | insert | 100.0000 ops/sec | 110.0000 ops/sec |" in comment
    assert "| ⚠️ Regression alert | select |" in comment
    assert "`2026-10-01_baseline` → `2026-10-02_candidate`" in comment


def test_valid_not_comparable_report_renders_reason_without_verdict() -> None:
    comment = pr_comment._render_comment(NOT_COMPARABLE)

    assert "not comparable" in comment
    assert "- no baseline with the same comparison identity" in comment
    assert "Overall status" not in comment
    assert "regressions detected" not in comment


def test_report_file_and_stdin_render_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "report.json"
    path.write_text(json.dumps(COMPARABLE), encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["pr_comment.py", str(path)])
    assert pr_comment.main() == 0
    from_file = capsys.readouterr().out

    assert _run(monkeypatch, json.dumps(COMPARABLE)) == 0
    assert capsys.readouterr().out == from_file
    assert "Overall status: **alert**" in from_file
