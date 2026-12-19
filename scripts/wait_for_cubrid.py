"""Wait until a CUBRID broker accepts a pycubrid connection (no MySQL involved).

Usage: python scripts/wait_for_cubrid.py [--host localhost] [--port 33000] [--db benchdb]
                                         [--timeout 180] [--interval 3]
Exit status 0 once ``SELECT 1`` succeeds, 1 on timeout, 2 for an invalid option.
``--timeout`` and ``--interval`` must be finite numbers of seconds greater than zero. A retry
sleep never runs past the deadline, and no new attempt starts after it; an attempt already in
progress at the deadline is not cancelled.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time


def _positive_seconds(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(
            f"must be a finite number of seconds greater than 0, got {text!r}"
        )
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--host", default=os.getenv("CUBRID_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("CUBRID_PORT", "33000")))
    parser.add_argument("--db", default=os.getenv("CUBRID_DB", "benchdb"))
    parser.add_argument("--timeout", type=_positive_seconds, default=180.0)
    parser.add_argument("--interval", type=_positive_seconds, default=3.0)
    args = parser.parse_args(argv)

    import pycubrid

    deadline = time.monotonic() + args.timeout
    last_error = "no attempt"
    while time.monotonic() < deadline:
        try:
            conn = pycubrid.connect(
                host=args.host, port=args.port, database=args.db, user="dba", password=""
            )
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                cursor.fetchone()
            finally:
                conn.close()
        except Exception as exc:  # noqa: BLE001 - keep retrying until the deadline
            last_error = f"{type(exc).__name__}: {exc}"
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(args.interval, remaining))
            continue
        print(f"CUBRID ready at {args.host}:{args.port}/{args.db}")
        return 0
    sys.stderr.write(
        f"CUBRID not ready at {args.host}:{args.port}/{args.db} after {args.timeout:.0f}s "
        f"({last_error})\n"
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
