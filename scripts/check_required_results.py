"""Fail when a lane that reported success is missing a required result file.

Artifact uploads in ``bench.yml`` use ``if-no-files-found: warn`` so that an early failure is
not followed by misleading "no files found" errors. This check is the separate gate that keeps
a *successful* required measurement from passing without its evidence.

    python scripts/check_required_results.py --lane pinned --dir results/pinned
    python scripts/check_required_results.py --lane outcomes --dir results --outcomes "a=success"

``--outcomes`` (full lane) lists optional track outcomes as ``name=outcome`` pairs. Optional
failures are reported as warnings and in the job summary; they do not fail this step.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

REQUIRED: dict[str, tuple[str, ...]] = {
    "pinned": (
        "source.txt",
        "pip-freeze.txt",
        "versions.json",
        "tier0.xml",
        "python_tier1_pycubrid.json",
        "candidate/run.yaml",
        "candidate/raw/results.json",
        "comparison/regression_report.json",
    ),
    "full": ("python_tier1.json",),
    # Report optional track outcomes only; nothing is required.
    "outcomes": (),
}
PYTEST_BENCHMARK_FILES = {"python_tier1_pycubrid.json", "python_tier1.json"}


def _benchmark_problem(path: Path) -> str | None:
    """Describe why a pytest-benchmark result holds no benchmark records, or return None.

    The collection must be a nonempty JSON list: a truthy string or object under
    ``benchmarks`` contains no records, so it must not satisfy the gate.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return f"required result is not valid UTF-8: {path}"
    except json.JSONDecodeError as exc:
        return f"required result is not valid JSON ({exc.msg}): {path}"
    except OSError as exc:
        return f"required result could not be read ({exc.strerror or exc}): {path}"
    if not isinstance(payload, dict):
        return f"required result is a JSON {type(payload).__name__}, not an object: {path}"
    benchmarks = payload.get("benchmarks")
    if benchmarks is None or benchmarks == []:
        return f"required result has no benchmarks: {path}"
    if not isinstance(benchmarks, list):
        return (
            f"required result has 'benchmarks' of type {type(benchmarks).__name__}, "
            f"not a list: {path}"
        )
    return None


def missing_results(lane: str, directory: Path) -> list[str]:
    problems: list[str] = []
    for relative in REQUIRED[lane]:
        path = directory / relative
        if not path.is_file() or path.stat().st_size == 0:
            problems.append(f"missing or empty required result: {path}")
            continue
        if relative in PYTEST_BENCHMARK_FILES:
            problem = _benchmark_problem(path)
            if problem:
                problems.append(problem)
    return problems


def parse_outcomes(text: str) -> dict[str, str]:
    outcomes: dict[str, str] = {}
    for item in text.split():
        name, _, outcome = item.partition("=")
        outcomes[name] = outcome
    return outcomes


def _summary(lines: list[str]) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--lane", choices=sorted(REQUIRED), required=True)
    parser.add_argument("--dir", required=True)
    parser.add_argument("--outcomes", default="")
    args = parser.parse_args(argv)

    lines: list[str] = []
    problems = missing_results(args.lane, Path(args.dir))
    if REQUIRED[args.lane]:
        lines += [f"### Required results ({args.lane} lane)", ""]
    for relative in REQUIRED[args.lane]:
        path = Path(args.dir) / relative
        if not path.is_file() or path.stat().st_size == 0:
            state = "missing"
        elif any(relative in p for p in problems):
            state = "invalid"
        else:
            state = "ok"
        lines.append(f"- `{relative}`: {state}")

    outcomes = parse_outcomes(args.outcomes)
    if outcomes:
        lines += ["", "### Optional tracks", "", "| Track | Outcome |", "| --- | --- |"]
        for name, outcome in outcomes.items():
            lines.append(f"| {name} | {outcome or 'not run'} |")
            if outcome not in ("success", "skipped", ""):
                print(f"::warning::optional track {name} finished with outcome {outcome}")
    _summary(lines)

    for problem in problems:
        print(f"::error::{problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
