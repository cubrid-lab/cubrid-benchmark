# pyright: basic
from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path

STATUS_ICON = {
    "improved": "✅",
    "neutral": "✅",
    "alert": "⚠️",
    "fail": "❌",
}

STATUS_LABEL = {
    "improved": "Improved",
    "neutral": "Within threshold",
    "alert": "Regression alert",
    "fail": "Regression fail",
}


def _load_report(path_arg: str | None) -> dict[str, object]:
    if path_arg:
        return json.loads(Path(path_arg).read_text(encoding="utf-8"))
    return json.load(sys.stdin)


def _as_float(value: object, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    return default


def _as_str(value: object, default: str) -> str:
    if isinstance(value, str):
        return value
    return default


REGRESSION_STATUSES = ("pass", "alert", "fail")
COUNT_FIELDS = ("total_operations", "improved", "alert_regressions", "fail_regressions")
NUMBER_FIELDS = ("baseline", "candidate", "absolute_delta", "percent_change")


def _require_count(summary: Mapping[str, object], field: str) -> int:
    value = summary.get(field)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"summary.{field} must be a non-negative integer, got {value!r}")
    return value


def _validate_operations(operations: list[object], total: int) -> None:
    """A regression verdict needs measured operations, not an empty or malformed list."""
    if not operations:
        raise ValueError("report has no operations; refusing to render a regression verdict")
    if total != len(operations):
        raise ValueError(
            f"summary.total_operations is {total} but the report lists {len(operations)} operations"
        )
    for index, operation in enumerate(operations):
        if not isinstance(operation, Mapping):
            raise ValueError(f"operations[{index}] is not an object")
        name = operation.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError(f"operations[{index}].name must be a non-empty string")
        status = operation.get("status")
        if status not in STATUS_ICON:
            raise ValueError(f"operations[{index}] ({name}) has unrecognized status {status!r}")
        for field in NUMBER_FIELDS:
            value = operation.get(field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"operations[{index}] ({name}).{field} must be a finite number")


def _render_comment(report: object) -> str:
    if not isinstance(report, Mapping):
        raise ValueError("compare report must be a JSON object")
    provenance = report.get("provenance", {})
    summary = report.get("summary")
    operations = report.get("operations", [])

    if summary is None:
        raise ValueError("compare report has no summary")
    if (
        not isinstance(provenance, Mapping)
        or not isinstance(summary, Mapping)
        or not isinstance(operations, list)
    ):
        raise ValueError("Invalid compare report structure")

    status_value = summary.get("overall_status")
    if status_value is None:
        raise ValueError("summary.overall_status is missing")
    if status_value != "not_comparable" and status_value not in REGRESSION_STATUSES:
        raise ValueError(
            f"summary.overall_status {status_value!r} is not one of pass, alert, fail or "
            "not_comparable"
        )

    if status_value == "not_comparable":
        lines = [
            "## Benchmark Comparison: not comparable",
            "",
            "**Not comparable / needs fresh baseline.** No regression or improvement verdict.",
            (
                f"Candidate `{provenance.get('candidate_run_id', 'unknown')}` "
                f"(`{provenance.get('candidate_comparable_group', 'unknown-group')}`), baseline "
                f"`{provenance.get('baseline_run_id') or 'none selected'}`."
            ),
            "",
            "Reasons:",
            "",
        ]
        reasons = summary.get("reasons", [])
        if isinstance(reasons, list):
            lines.extend(f"- {reason}" for reason in reasons)
        return "\n".join(lines) + "\n"

    counts = {field: _require_count(summary, field) for field in COUNT_FIELDS}
    _validate_operations(operations, counts["total_operations"])
    improved = counts["improved"]
    total = counts["total_operations"]
    regressions = counts["alert_regressions"] + counts["fail_regressions"]
    overall_status = str(status_value)

    lines = [
        "## Benchmark Regression Report",
        "",
        (
            f"**Summary:** {improved}/{total} operations improved, "
            f"{regressions} regressions detected."
        ),
        (
            f"Compared `{provenance.get('baseline_run_id', 'unknown')}` → "
            f"`{provenance.get('candidate_run_id', 'unknown')}` "
            f"in `{provenance.get('comparable_group', 'unknown-group')}`."
        ),
        f"Overall status: **{overall_status}**",
        "",
        "| Status | Operation | Baseline | Candidate | Δ | Δ% |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]

    for operation in operations:
        if not isinstance(operation, Mapping):
            continue
        status = _as_str(operation.get("status", "neutral"), "neutral")
        lines.append(
            "| {icon} {label} | {name} | {baseline:.4f} {unit} | {candidate:.4f} {unit} | "
            "{delta:+.4f} | {change:+.2f}% |".format(
                icon=STATUS_ICON.get(status, "ℹ️"),
                label=STATUS_LABEL.get(status, status.title()),
                name=_as_str(operation.get("name", "unknown"), "unknown"),
                baseline=_as_float(operation.get("baseline", 0.0)),
                candidate=_as_float(operation.get("candidate", 0.0)),
                unit=_as_str(operation.get("unit", "ops/sec"), "ops/sec"),
                delta=_as_float(operation.get("absolute_delta", 0.0)),
                change=_as_float(operation.get("percent_change", 0.0)),
            )
        )

    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render a GitHub PR comment from compare_runs output."
    )
    parser.add_argument(
        "report", nargs="?", help="Path to the compare_runs JSON report (defaults to stdin)"
    )
    args = parser.parse_args()

    try:
        report = _load_report(args.report)
        sys.stdout.write(_render_comment(report))
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
