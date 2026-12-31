"""Run one benchmark command and record the peak RSS of that measured child process.

What is measured: ``resource.getrusage(RUSAGE_CHILDREN).ru_maxrss`` after the command exits is
the high-water RSS over all waited-for children of this wrapper. It equals the measured child's
own peak RSS only when this wrapper has had no earlier child (the value before the command is
0). That is the supported, one-child-per-fresh-wrapper case (the ``Makefile`` starts a new
wrapper for each command).

If an earlier child already left a high-water mark, the measured child's peak cannot be
recovered from it (a smaller child would show no change). ``child_peak_rss_kb`` is then
``null`` and ``child_peak_rss_unavailable`` says why, instead of a misleading number. This is
peak resident memory of the child process, not allocated bytes, not in-process growth, not the
Python heap (``tracemalloc``) and not the database server's memory.

Units: Linux reports ``ru_maxrss`` in KiB and macOS in bytes (converted to KiB here). On other
platforms the unit is unknown and the value is reported as unavailable.

Exit status: the command's own non-zero status is returned unchanged. When the command succeeds
but does not write its result file (any earlier file is removed before the command starts), or
writes one that is not valid UTF-8 JSON or contains a non-finite number (NaN, Infinity, -Infinity,
or a number such as 1e999 that overflows to infinity), the exit status is 2 and ``result_status``
records which. The metrics file is always written as strict JSON with no non-finite numbers. When
``--metrics-json`` names the same file as ``--result-json`` (including a
relative/absolute alias or a link to it), the wrapper exits 2 before removing anything or
starting the command, because writing the metrics would replace the raw benchmark result. A
missing command after ``--`` also exits 2 before anything is removed. A command that cannot be
started (not found, not executable) prints one ERROR line, exits 2 and writes metrics with
``returncode: null`` and ``start_error``, so no earlier metrics file is left looking current.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import resource
import subprocess
import sys
from pathlib import Path

EXIT_RESULT_MISSING = 2
EXIT_USAGE = 2

# ru_maxrss unit -> divisor to KiB
RU_MAXRSS_UNITS = {"linux": ("KiB", 1), "darwin": ("bytes", 1024)}


def _parse_finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"non-finite JSON number: {text}")
    return value


def _reject_json_constant(token: str) -> float:
    raise ValueError(f"non-finite JSON number: {token}")


def _read_result(path: Path) -> tuple[str, object]:
    if not path.exists():
        return "missing", None
    try:
        return "ok", json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=_reject_json_constant,
            parse_float=_parse_finite_float,
        )
    except ValueError as exc:  # JSONDecodeError, UnicodeDecodeError and non-finite numbers
        return "invalid_json", str(exc)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run benchmark command and collect the measured child's peak RSS.",
    )
    parser.add_argument(
        "--result-json",
        required=True,
        help="Path to benchmark result JSON produced by command.",
    )
    parser.add_argument(
        "--metrics-json",
        default=None,
        help="Path to metrics output JSON. Defaults to <result>.metrics.json.",
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="Command to execute (prefix with '--').",
    )
    return parser.parse_args(argv)


def _link_key(path: Path) -> Path:
    """The path with its directory resolved and its last component kept, links included."""
    try:
        return path.parent.resolve() / path.name
    except (OSError, RuntimeError):
        return path.absolute()


def _link_chain_reaches(start: Path, target: Path) -> bool:
    """True when following ``start``'s links one at a time reaches ``target``.

    Every hop is compared with ``target``, and the walk stops at the first path it has
    already seen, so it also works when the links form a loop, where ``resolve()`` and
    ``samefile()`` fail, and it has no fixed limit on the chain's length.
    """
    goal = _link_key(target)
    current = _link_key(start)
    seen: set[Path] = set()
    while current not in seen:
        if current == goal:
            return True
        seen.add(current)
        if not current.is_symlink():
            return False
        try:
            current = _link_key(current.parent / os.readlink(current))
        except OSError:
            return False
    return False


def _same_file(first: Path, second: Path) -> bool:
    """True when two paths name one file: equal as written, one links to the other, equal
    after resolution, or the same existing inode."""
    if first.absolute() == second.absolute():
        return True
    if _link_chain_reaches(first, second) or _link_chain_reaches(second, first):
        return True
    try:
        if first.resolve() == second.resolve():
            return True
    except (OSError, RuntimeError):
        # A symlink loop (RuntimeError before Python 3.13) cannot be resolved. A loop through
        # the other path was caught above, so a stale result that only loops to itself is
        # removed below and the command writes a new one.
        pass
    try:
        return first.samefile(second)
    except OSError:  # either path does not exist yet, so they cannot share an inode
        return False


def _normalize_command(command: list[str]) -> list[str]:
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise ValueError("command is required after '--'")
    return command


def memory_metrics(before: int, after: int, platform: str) -> dict[str, object]:
    """Interpret two ``RUSAGE_CHILDREN.ru_maxrss`` readings around one measured child."""
    unit, divisor = RU_MAXRSS_UNITS.get(platform, ("unknown", 0))
    memory: dict[str, object] = {
        "platform": platform,
        "ru_maxrss_unit": unit,
        "measured_children": 1,
        "rusage_children_before_raw": before,
        "rusage_children_after_raw": after,
        # Compatibility fields (deprecated). The delta equals the child's peak only when the
        # before value is 0; read child_peak_rss_kb instead.
        "rusage_children_before_kb": before // divisor if divisor else None,
        "rusage_children_after_kb": after // divisor if divisor else None,
        "peak_rss_delta_kb": max(after - before, 0) // divisor if divisor else None,
        "child_peak_rss_kb": None,
    }
    if not divisor:
        memory["child_peak_rss_unavailable"] = f"ru_maxrss unit is unknown on {platform!r}"
    elif before != 0:
        memory["child_peak_rss_unavailable"] = (
            "this wrapper already had a child with a high-water RSS of "
            f"{before // divisor} KiB; the measured child's own peak cannot be derived. Run "
            "each measured command in a fresh collect_metrics.py process."
        )
    else:
        memory["child_peak_rss_kb"] = after // divisor
    return memory


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        command = _normalize_command(args.command)
    except ValueError as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return EXIT_USAGE

    result_path = Path(args.result_json)
    metrics_path = (
        Path(args.metrics_json) if args.metrics_json else result_path.with_suffix(".metrics.json")
    )

    if _same_file(result_path, metrics_path):
        sys.stderr.write(
            f"ERROR: --metrics-json {str(metrics_path)!r} is the same file as --result-json "
            f"{str(result_path)!r}; writing the metrics would replace the raw benchmark result. "
            "Choose a different --metrics-json path.\n"
        )
        return EXIT_USAGE

    # The command must write the result now: a stale file from an earlier run is not its output.
    result_path.unlink(missing_ok=True)
    usage_before = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        completed = subprocess.run(command, check=False)
    except OSError as exc:
        sys.stderr.write(f"ERROR: cannot start command {command[0]!r}: {exc}\n")
        _write_json(
            metrics_path,
            {
                "result_file": str(result_path),
                "result_status": "missing",
                "result": {},
                "metrics": {"command": command, "returncode": None, "start_error": str(exc)},
            },
        )
        return EXIT_USAGE
    usage_after = resource.getrusage(resource.RUSAGE_CHILDREN)

    memory = memory_metrics(int(usage_before.ru_maxrss), int(usage_after.ru_maxrss), sys.platform)
    if "child_peak_rss_unavailable" in memory:
        sys.stderr.write(
            f"WARNING: child_peak_rss_kb unavailable: {memory['child_peak_rss_unavailable']}\n"
        )

    result_status, result_payload = _read_result(result_path)
    artifact_payload = {
        "result_file": str(result_path),
        "result_status": result_status,
        "result": result_payload if result_status == "ok" else {},
        "metrics": {
            "command": command,
            "returncode": completed.returncode,
            "memory": memory,
        },
    }
    if result_status == "invalid_json":
        artifact_payload["result_error"] = result_payload
    _write_json(metrics_path, artifact_payload)

    if completed.returncode != 0:
        return completed.returncode
    if result_status != "ok":
        sys.stderr.write(f"ERROR: command succeeded but its result file is {result_status}\n")
        return EXIT_RESULT_MISSING
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
