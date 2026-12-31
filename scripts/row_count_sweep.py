#!/usr/bin/env python3
"""Row-count sweep: measure pycubrid SELECT fetch latency at varying result set sizes."""

import argparse
import json
import math
import platform
import statistics
import time
from pathlib import Path

import pycubrid
from pycubrid.connection import Connection

ROW_COUNTS = [100, 500, 1000, 5000, 10000]


def percentile(data: list[float], p: float) -> float:
    sorted_data = sorted(data)
    n = len(sorted_data)
    k = (n - 1) * p / 100.0
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_data[int(k)]
    return sorted_data[f] * (c - k) + sorted_data[c] * (k - f)


def compute_stats(times_ns: list[int]) -> dict:
    times_ms = [t / 1_000_000 for t in times_ns]
    mean = statistics.mean(times_ms)
    stdev = statistics.stdev(times_ms) if len(times_ms) > 1 else 0.0
    cv = (stdev / mean * 100) if mean > 0 else 0.0
    return {
        "mean_ms": round(mean, 4),
        "stdev_ms": round(stdev, 4),
        "p50_ms": round(percentile(times_ms, 50), 4),
        "p95_ms": round(percentile(times_ms, 95), 4),
        "p99_ms": round(percentile(times_ms, 99), 4),
        "cv_pct": round(cv, 2),
        "min_ms": round(min(times_ms), 4),
        "max_ms": round(max(times_ms), 4),
        "count": len(times_ms),
    }


def _close_cursor_safely(cur, has_active_error: bool) -> None:
    """Close cursor; suppress close failure only if an operation error is already active."""
    try:
        cur.close()
    except Exception as close_err:
        if has_active_error:
            print(f"[CLEANUP ERROR] cursor close failed: {close_err}", flush=True)
        else:
            raise


def setup_table(
    conn: Connection,
    row_count: int,
    on_table_created=None,
) -> None:
    cur = conn.cursor()
    active_error = False
    try:
        cur.execute("DROP TABLE IF EXISTS bench_sweep")
        cur.execute("""
            CREATE TABLE bench_sweep (
                id INT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(200) NOT NULL,
                age INT NOT NULL
            )
        """)
        conn.commit()
        if on_table_created is not None:
            on_table_created()

        for i in range(1, row_count + 1):
            cur.execute(
                "INSERT INTO bench_sweep (id, name, email, age) VALUES (?, ?, ?, ?)",
                (i, f"user_{i}", f"user_{i}@example.com", 20 + (i % 50)),
            )
        conn.commit()
    except BaseException:
        active_error = True
        raise
    finally:
        _close_cursor_safely(cur, active_error)


def teardown_table(conn: Connection) -> None:
    cur = conn.cursor()
    active_error = False
    try:
        cur.execute("DROP TABLE IF EXISTS bench_sweep")
        conn.commit()
    except BaseException:
        active_error = True
        raise
    finally:
        _close_cursor_safely(cur, active_error)


def bench_select_fetch(conn: Connection, row_count: int, iterations: int, warmup: int) -> dict:
    execute_times: list[int] = []
    fetch_times: list[int] = []

    query = f"SELECT id, name, email, age FROM bench_sweep WHERE id <= {row_count}"

    for i in range(warmup + iterations):
        cur = conn.cursor()
        active_error = False
        try:
            t0 = time.perf_counter_ns()
            cur.execute(query)
            t1 = time.perf_counter_ns()

            rows = cur.fetchall()
            t2 = time.perf_counter_ns()

            assert len(rows) == row_count, f"Expected {row_count} rows, got {len(rows)}"

            if i >= warmup:
                execute_times.append(t1 - t0)
                fetch_times.append(t2 - t1)
        except BaseException:
            active_error = True
            raise
        finally:
            _close_cursor_safely(cur, active_error)

    return {
        "execute": compute_stats(execute_times),
        "fetch": compute_stats(fetch_times),
        "total": compute_stats([e + f for e, f in zip(execute_times, fetch_times)]),
    }


def _get_pycubrid_version() -> str:
    """Get the pycubrid version string, or 'unknown' if unavailable."""
    try:
        return getattr(pycubrid, "__version__", "unknown")
    except Exception:
        return "unknown"


def _get_python_version() -> str:
    """Get the Python interpreter version string (e.g. 'CPython 3.12.8')."""
    impl = platform.python_implementation()
    version = platform.python_version()
    return f"{impl} {version}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Row-count sweep benchmark")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=33000)
    parser.add_argument("--db", default="benchdb")
    parser.add_argument("--user", default="dba")
    parser.add_argument("--password", default="")
    parser.add_argument("--iterations", type=int, default=200)
    parser.add_argument("--warmup", type=int, default=50)
    parser.add_argument("--max-rows", type=int, default=10_000)
    parser.add_argument("--output", type=str, default="sweep.json")
    args = parser.parse_args()
    if args.iterations <= 0:
        parser.error("--iterations must be greater than 0")
    if args.warmup < 0:
        parser.error("--warmup must be 0 or greater")
    if args.max_rows < ROW_COUNTS[0]:
        parser.error(f"--max-rows must be at least {ROW_COUNTS[0]}")

    output_path = Path(args.output)
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        parser.error(f"cannot create output folder {output_path.parent}: {e}")

    conn = None
    bench_sweep_created = False
    original_error: Exception | None = None
    results: dict | None = None

    def _mark_created() -> None:
        nonlocal bench_sweep_created
        bench_sweep_created = True

    cleanup_errors: list[str] = []

    try:
        conn = Connection(
            host=args.host,
            port=args.port,
            database=args.db,
            user=args.user,
            password=args.password,
        )
        conn.autocommit = False

        print(f"Setting up table with {args.max_rows} rows...")
        setup_table(conn, args.max_rows, on_table_created=_mark_created)
        bench_sweep_created = True

        results = {
            "metadata": {
                "tool": "row_count_sweep.py",
                "pycubrid_version": _get_pycubrid_version(),
                "python_version": _get_python_version(),
                "iterations": args.iterations,
                "warmup": args.warmup,
                "timer": "time.perf_counter_ns()",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            },
            "sweep": {},
        }

        row_counts = [rc for rc in ROW_COUNTS if rc <= args.max_rows]

        for rc in row_counts:
            print(f"  Benchmarking {rc:>5d} rows ({args.iterations} iterations)...")
            sweep_result = bench_select_fetch(conn, rc, args.iterations, args.warmup)
            results["sweep"][str(rc)] = sweep_result
    except Exception as e:
        original_error = e
        print(f"\n[ERROR] Benchmark failed: {e}", flush=True)
    finally:
        if bench_sweep_created and conn is not None:
            try:
                teardown_table(conn)
            except Exception as cleanup_e:
                cleanup_errors.append(str(cleanup_e))
                print(
                    f"[CLEANUP ERROR] teardown_table failed: {cleanup_e}",
                    flush=True,
                )

        if conn is not None:
            try:
                conn.close()
            except Exception as close_e:
                cleanup_errors.append(str(close_e))
                print(
                    f"[CLEANUP ERROR] connection close failed: {close_e}",
                    flush=True,
                )

    if original_error is not None:
        raise original_error
    if cleanup_errors:
        raise RuntimeError(f"Cleanup failed: {cleanup_errors[0]}")

    if results is not None:
        output_path.write_text(json.dumps(results, indent=2) + "\n")
        print(f"\nResults written to {output_path}")

        print("\n--- Row-Count Sweep Summary ---")
        print(
            f"{'Rows':>6s}  {'Execute (ms)':>13s}  {'Fetch (ms)':>11s}  "
            f"{'Total (ms)':>11s}  {'ms/row':>8s}"
        )
        print("-" * 60)
        for rc_str, data in results["sweep"].items():
            rc = int(rc_str)
            exe = data["execute"]["mean_ms"]
            fetch = data["fetch"]["mean_ms"]
            total = data["total"]["mean_ms"]
            per_row = fetch / rc * 1000 if rc > 0 else 0
            print(f"{rc:>6d}  {exe:>13.3f}  {fetch:>11.3f}  {total:>11.3f}  {per_row:>7.3f}µs")


if __name__ == "__main__":
    main()
