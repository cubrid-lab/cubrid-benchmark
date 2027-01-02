"""Rendered Markdown and HTML output of generate_report.py."""

from __future__ import annotations

import importlib.util
import json
import sys
from html import escape as html_escape
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "generate_report_rendering", ROOT / "scripts" / "generate_report.py"
)
assert _spec.loader is not None
generate_report = cast(Any, importlib.util.module_from_spec(_spec))
sys.modules[_spec.name] = generate_report
_spec.loader.exec_module(generate_report)


def _run_main(monkeypatch: pytest.MonkeyPatch, args: list[str]) -> int:
    monkeypatch.setattr(sys, "argv", ["generate_report.py", *args])
    return int(generate_report.main())


def _payload(name: str, value: float, *, timestamp: str = "2026-04-12T12:00:00Z") -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "metadata": {
            "timestamp": timestamp,
            "git_sha": "abc123",
            "git_branch": "main",
            "runner_id": "runner-1",
            "benchmark_suite": "suite-a",
        },
        "provenance": {
            "hardware": {
                "hostname": "host-1",
                "cpu": "cpu-1",
                "cores": 8,
                "memory_gb": 16.0,
                "os": "Linux",
                "kernel": "6.8.0",
            },
            "software": {"python": "CPython 3.12.0", "docker": "26.1.0", "cubrid_server": "11.2"},
            "drivers": {"pycubrid": "0.5.0"},
        },
        "results": [
            {
                "name": name,
                "unit": "ops/sec",
                "value": value,
                "range": "+/- 1.2%",
                "tier": "tier2",
                "language": "python",
                "driver": "pycubrid",
                "database": "cubrid",
                "extra": {"rounds": 5},
            }
        ],
        "comparable_group": "group-1",
        "source_path": "current.json",
    }


def _write_json(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


SPECIAL_NAME = 'op_<improved> & "quoted"'
CASES = [
    (SPECIAL_NAME, 120.0, 100.0, "+20.00%", "Improved"),
    ("op_neutral", 100.0, 100.0, "+0.00%", "Neutral"),
    ("op_alert", 94.0, 100.0, "-6.00%", "Alert regression"),
    ("op_fail", 85.0, 100.0, "-15.00%", "Fail regression"),
    ("op_missing_in_input", None, 100.0, "n/a", "Unavailable"),
]


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    current = {
        "schema_version": "2.0",
        "metadata": {
            "timestamp": "2026-04-12T12:00:00Z",
            "git_sha": "abc123",
            "git_branch": "main",
            "runner_id": "runner-1",
            "benchmark_suite": "suite-a",
        },
        "provenance": {
            "hardware": {
                "hostname": "host-1",
                "cpu": "cpu-1",
                "cores": 8,
                "memory_gb": 16.0,
                "os": "Linux",
                "kernel": "6.8.0",
            },
            "software": {"python": "CPython 3.12.0", "docker": "26.1.0", "cubrid_server": "11.2"},
            "drivers": {"pycubrid": "0.5.0"},
        },
        "results": [
            {
                "name": name,
                "unit": "ops/sec",
                "value": value,
                "range": "+/- 1.2%",
                "tier": "tier2",
                "language": "python",
                "driver": "pycubrid",
                "database": "cubrid",
                "extra": {"rounds": 5},
            }
            for name, value, _, _, _ in CASES
            if value is not None
        ],
        "comparable_group": "group-1",
        "source_path": "current.json",
    }
    baseline = {
        **current,
        "metadata": {**current["metadata"], "timestamp": "2026-04-05T12:00:00Z"},
        "results": [
            {
                "name": name,
                "unit": "ops/sec",
                "value": baseline_value,
                "range": "+/- 1.2%",
                "tier": "tier2",
                "language": "python",
                "driver": "pycubrid",
                "database": "cubrid",
                "extra": {"rounds": 5},
            }
            for name, _, baseline_value, _, _ in CASES
        ],
        "source_path": "baseline.json",
    }
    return _write_json(tmp_path / "current.json", current), _write_json(
        tmp_path / "baseline.json", baseline
    )


def test_markdown_and_html_render_counts_values_and_escaped_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    current, baseline = _fixture(tmp_path)
    out_dir = tmp_path / "reports"
    assert (
        _run_main(
            monkeypatch,
            ["--input", str(current), "--baseline", str(baseline), "--output-dir", str(out_dir)],
        )
        == 0
    )
    markdown = (out_dir / "report.md").read_text(encoding="utf-8")
    html = (out_dir / "report.html").read_text(encoding="utf-8")

    counts = "1 improved, 1 neutral, 1 alerts, 1 fails, 1 unavailable"
    assert counts in markdown
    assert counts in html
    for name, value, baseline_value, percent, label in CASES:
        value_text = generate_report._format_number(value)
        baseline_text = generate_report._format_number(baseline_value)
        assert name in markdown
        assert html_escape(name) in html
        for text in (markdown, html):
            assert value_text in text
            assert baseline_text in text
            assert percent in text
            assert label in text

    assert SPECIAL_NAME not in html
    assert 'class="status-improved"' in html
    assert 'class="status-fail"' in html


@pytest.mark.parametrize(
    ("report_format", "expected", "unexpected"),
    [
        ("markdown", "report.md", "report.html"),
        ("html", "report.html", "report.md"),
    ],
)
def test_format_writes_only_the_requested_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    report_format: str,
    expected: str,
    unexpected: str,
) -> None:
    current, baseline = _fixture(tmp_path)
    out_dir = tmp_path / "only"
    assert (
        _run_main(
            monkeypatch,
            [
                "--input",
                str(current),
                "--baseline",
                str(baseline),
                "--output-dir",
                str(out_dir),
                "--format",
                report_format,
            ],
        )
        == 0
    )
    assert (out_dir / expected).is_file()
    assert not (out_dir / unexpected).exists()
