from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from benchmark_stats import (  # noqa: E402
    InvalidBenchmarkStats,
    observed_latency,
    range_percent,
    stddev,
    throughput,
)


def _read_input(path_arg: str | None) -> dict[str, object]:
    source = path_arg or "stdin"
    try:
        if path_arg:
            payload: object = json.loads(Path(path_arg).read_text(encoding="utf-8"))
        else:
            payload = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise InvalidBenchmarkStats(f"{source} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise InvalidBenchmarkStats(
            f"{source} must contain a JSON object, got {type(payload).__name__}"
        )
    return payload


def normalize(pytest_benchmark_json: Mapping[str, object]) -> list[dict[str, object]]:
    """Convert pytest-benchmark JSON to github-action-benchmark style entries.

    ``p95_latency`` / ``p99_latency`` appear only as observed percentiles of the recorded
    per-round samples (see ``scripts/benchmark_stats.py``); otherwise they are omitted and
    ``latency_percentiles_unavailable`` says why. Invalid statistics raise
    ``InvalidBenchmarkStats``.
    """
    benchmarks = pytest_benchmark_json.get("benchmarks", [])
    output: list[dict[str, object]] = []

    if not isinstance(benchmarks, list):
        raise InvalidBenchmarkStats("input has no pytest-benchmark 'benchmarks' list")

    # A malformed entry fails the whole conversion: skipping it would return a report that
    # silently lacks a workload.
    for index, entry in enumerate(benchmarks):
        if not isinstance(entry, Mapping):
            raise InvalidBenchmarkStats(
                f"benchmarks[{index}] is a {type(entry).__name__}, not a benchmark object"
            )
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise InvalidBenchmarkStats(f"benchmarks[{index}] has no benchmark name")
        stats = entry.get("stats")
        if not isinstance(stats, Mapping):
            raise InvalidBenchmarkStats(
                f"benchmarks[{index}] ({name}) has no 'stats' object, got {type(stats).__name__}"
            )
        value = throughput(name, stats)
        mean = float(stats["mean"])  # validated by throughput()

        result: dict[str, object] = {
            "name": name,
            "unit": "ops/sec",
            "value": round(value, 4),
            "range": range_percent(name, stddev(name, stats), mean),
        }
        result.update(observed_latency(name, stats))
        result["extra"] = "language=python tier=1 framework=pytest-benchmark"
        output.append(result)

    if not output:
        raise InvalidBenchmarkStats("no benchmark entries could be normalized")
    return output


def main() -> int:
    path_arg = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        normalized = normalize(_read_input(path_arg))
    except InvalidBenchmarkStats as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 2
    json.dump(normalized, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
