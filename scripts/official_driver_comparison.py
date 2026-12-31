#!/usr/bin/env python3
"""Compare one pycubrid build with one CUBRIDdb build on one CUBRID server, on demand.

``run`` checks who both drivers are, measures them with ``driver_baseline_bench.py`` in separate
processes, and writes a new immutable run folder. ``report`` rebuilds the report from such a folder.

A comparison is reported only when both drivers were identified, every trial of both exists, every
compared case was verified, and the two sides share one server, host, interpreter version, data set
and transaction policy. Anything else ends as ``not_measured`` with the reasons and exit status 1.
A missing CUBRIDdb never turns into a pycubrid-only result.

This compares pycubrid with CUBRIDdb only. pycubrid source against release is another question; the
pinned lanes and ``compare_runs.py`` answer it.

Usage:

    scripts/build_cubriddb.sh v11.3.0.51 /path/to/new-dir
    python scripts/official_driver_comparison.py run \
        --pycubrid-python .../bin/python --pycubrid 1.18.0 \
        --cubriddb-python /path/to/new-dir/venv/bin/python --cubriddb-commit <40-hex> \
        --cubrid-container cubrid-bench-114 --out-dir experiments/<slug>/runs/<date>_<label>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import shlex
import subprocess
import sys
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import cubriddb_build_record  # noqa: E402
import run_provenance  # noqa: E402
import summarize_driver_baseline as stats  # noqa: E402

HARNESS = SCRIPTS / "driver_baseline_bench.py"
PYCUBRID, CUBRIDDB = "pycubrid", "cubriddb"
SIDES = (PYCUBRID, CUBRIDDB)
COMMIT = re.compile(r"[0-9a-f]{40}")
MIN_TRIALS = 3
PROBE_TIMEOUT = 60
CAS_PORT = "33000/tcp"
# The addresses that a published port is bound to when it answers on a loopback address.
BOUND_TO = {"127.0.0.1": ("127.0.0.1", "0.0.0.0", ""), "::1": ("::1", "::", "")}
WORKERS = (1, 8, 32)
QUERIES_PER_WORKER = 200

# Cases with the same API call, inputs and commit policy on both sides.
CASES = {
    "connect_close": "connect + close",
    "select_pk": "SELECT by primary key",
    "insert_commit": "INSERT 1 row + commit",
    "update_commit": "UPDATE 1 row + commit",
    "delete_commit": "DELETE 1 row + commit",
    "executemany_100": "executemany 100 rows + commit",
    "executemany_1000": "executemany 1,000 rows + commit",
    "executemany_10000": "executemany 10,000 rows + commit",
    "fetchone_10000": "fetchone loop, 10,000 rows",
    "fetchmany_10000": "fetchmany(100) loop, 10,000 rows",
    "fetchall_10000": "fetchall, 10,000 rows",
}
# pycubrid's opt-in path against the same CUBRIDdb call; a separate table in the report.
PREPARED = {f"executemany_{n}_prepared": f"executemany_{n}" for n in (100, 1000, 10000)}

EXCLUDED = [
    ("fetch_size 1,000 and 10,000", "CUBRIDdb has no fetch size setting"),
    ("asyncio", "CUBRIDdb has no asyncio API"),
    ("execute without commit", "part of the INSERT, UPDATE and DELETE cases, not a finished write"),
    ("Python heap peak", "tracemalloc does not see the memory that CUBRIDdb allocates in C"),
]

# Runs inside each driver's own interpreter, so it must not need this repository.
PROBE = """
import hashlib, importlib.metadata, json, pathlib, platform, sys
side, host, port, db, user, password = sys.argv[1:]
out = {"python": platform.python_implementation() + " " + platform.python_version()}
if side == "pycubrid":
    import pycubrid
    dist = importlib.metadata.distribution("pycubrid")
    direct = json.loads(dist.read_text("direct_url.json") or "{}")
    out.update(module=pycubrid.__file__, version=pycubrid.__version__,
               metadata_version=dist.version,
               commit=direct.get("vcs_info", {}).get("commit_id"), direct_url=bool(direct))
    conn = pycubrid.connect(host=host, port=int(port), database=db, user=user, password=password)
else:
    import CUBRIDdb, _cubrid
    record = pathlib.Path(sys.prefix) / "cubriddb-build.json"
    extension = pathlib.Path(_cubrid.__file__).read_bytes()
    out.update(module=CUBRIDdb.__file__,
               metadata_version=importlib.metadata.version("cubrid-python"),
               extension_sha256=hashlib.sha256(extension).hexdigest(),
               build=json.loads(record.read_text()) if record.is_file() else None)
    conn = CUBRIDdb.connect("CUBRID:%s:%s:%s:::" % (host, port, db), user, password)
cur = conn.cursor()
cur.execute("SELECT version()")
out["server_build"] = str(cur.fetchone()[0])
cur.close()
conn.close()
print(json.dumps(out))
"""


class NotMeasured(Exception):
    """The comparison cannot be made; ``problems`` says why."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


# ------------------------------------------------------------------------- identity


def probe(python: str, side: str, server: Mapping[str, Any]) -> dict[str, Any]:
    command = [
        python,
        "-I",
        "-c",
        PROBE,
        side,
        server["host"],
        str(server["port"]),
        server["db"],
        server["user"],
        server["password"],
    ]
    try:
        done = subprocess.run(
            command, capture_output=True, text=True, timeout=PROBE_TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        # Its text repeats the command, which holds the password.
        raise NotMeasured([f"{side}: no answer within {PROBE_TIMEOUT} seconds"]) from None
    except OSError as exc:
        raise NotMeasured([f"{side}: the interpreter could not run: {exc}"]) from exc
    if done.returncode != 0:
        reason = (done.stderr.strip().splitlines() or ["no output"])[-1]
        raise NotMeasured([f"{side}: the driver could not be loaded or connected: {reason}"])
    return json.loads(done.stdout.strip().splitlines()[-1])


def identity_problems(
    found: Mapping[str, Mapping[str, Any]], pycubrid: str, cubriddb_commit: str
) -> list[str]:
    """Compare what the interpreters loaded with what the caller asked to measure."""
    problems = []
    ours, official = found[PYCUBRID], found[CUBRIDDB]
    if ours["version"] != ours["metadata_version"]:
        problems.append(
            f"pycubrid.__version__ {ours['version']} is not the installed "
            f"{ours['metadata_version']}"
        )
    if COMMIT.fullmatch(pycubrid):
        if ours["commit"] != pycubrid:
            problems.append(f"pycubrid was built from {ours['commit']}, expected commit {pycubrid}")
    elif ours["direct_url"]:
        problems.append("pycubrid was not installed from the package index; pass its full commit")
    elif ours["version"] != pycubrid:
        problems.append(f"pycubrid {ours['version']} is installed, expected {pycubrid}")

    build = official.get("build")
    if not build:
        problems.append("CUBRIDdb has no cubriddb-build.json; build it with build_cubriddb.sh")
    else:
        if build.get("commit") != cubriddb_commit:
            problems.append(
                f"CUBRIDdb was built from {build.get('commit')}, expected {cubriddb_commit}"
            )
        if build.get("extension_sha256") != official["extension_sha256"]:
            problems.append("the loaded CUBRIDdb extension is not the one the build recorded")
        if not COMMIT.fullmatch(str(build.get("cci_commit"))):
            problems.append("the CUBRIDdb build does not record its CCI commit")
        problems += cubriddb_build_record.build_problems(
            build.get("cci_build_type"), build.get("compiler_flags")
        )
    for key in ("python", "server_build"):
        if ours[key] != official[key]:
            problems.append(f"the drivers do not share one {key}: {ours[key]} and {official[key]}")
    return problems


def driver_commit(side: str, found: Mapping[str, Any]) -> str:
    """The build that a trial records for its driver."""
    if side == CUBRIDDB:
        return str((found["build"] or {}).get("commit"))
    return found["commit"] or f"pypi:{found['version']}"


def container_image(name: str, host: str, port: int) -> tuple[str, str]:
    """Name and id of the container's image, once it is known to serve the measured endpoint."""
    image = run_provenance._run("docker", "inspect", "--format", "{{.Config.Image}}", name)
    used = run_provenance._run("docker", "inspect", "--format", "{{.Image}}", name)
    tagged = run_provenance._run("docker", "image", "inspect", "--format", "{{.Id}}", image)
    if not image or not used or used != tagged:
        raise NotMeasured([f"cannot tell which image container {name!r} runs"])
    ports = run_provenance._run(
        "docker", "inspect", "--format", "{{json .NetworkSettings.Ports}}", name
    )
    bindings = (json.loads(ports or "{}") or {}).get(CAS_PORT) or []
    if not any(
        b.get("HostIp") in BOUND_TO.get(host, ()) and b.get("HostPort") == str(port)
        for b in bindings
    ):
        raise NotMeasured([f"container {name!r} does not publish CUBRID on {host} port {port}"])
    return image, used


# --------------------------------------------------------------------------- report


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise NotMeasured([f"{path.name} is missing or not valid JSON"]) from None


def load_plan(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "raw" / "drivers.json"
    plan = _read(path)
    try:
        identity_problems(plan["found"], plan["expected"][PYCUBRID], plan["expected"][CUBRIDDB])
        for side in SIDES:
            found = plan["found"][side]
            found["module"], found["metadata_version"], driver_commit(side, found)
        for key in ("ref", "compiler") if plan["found"][CUBRIDDB]["build"] else ():
            plan["found"][CUBRIDDB]["build"][key]
        plan["prepared_batch"]
        if type(plan["trials"]) is not int:
            raise TypeError("trials is not a whole number")
        # The first recorded run has no "found_after"; a run writes null until its trials end.
        after = plan.get("found_after", plan["found"])
        if after is None:
            raise NotMeasured(["the run was interrupted before its last check"])
        if after != plan["found"]:
            raise NotMeasured(["a driver or the server changed while the trials ran"])
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise NotMeasured([f"{path.name} is incomplete: {exc!r}"]) from None
    return plan


def load_trials(run_dir: Path) -> dict[str, list[dict[str, Any]]]:
    return {
        side: [_read(path) for path in sorted((run_dir / "raw").glob(f"{side}_t*.json"))]
        for side in SIDES
    }


def _durations(samples: Any) -> bool:
    """Whether ``samples`` is a nonempty list of positive, finite numbers."""
    return (
        isinstance(samples, list)
        and bool(samples)
        and all(type(s) in (int, float) and 0 < s <= sys.float_info.max for s in samples)
    )


def _one_trial_problems(
    trial: Mapping[str, Any],
    side: str,
    required: list[str],
    expected: Mapping[str, Any],
    python: str,
) -> list[str]:
    problems = []
    meta, name = trial["metadata"], f"{side} trial {trial['metadata']['trial']}"
    driver = meta["driver"]
    if meta["label"] != side or driver["driver"].lower() != side:
        problems.append(f"{name}: measured {driver['driver']}")
    if meta["quick"]:
        problems.append(f"{name}: a --quick smoke run, not a measurement")
    for key, value in expected.items():
        if driver[key] != value:
            problems.append(f"{name}: driver {key} {driver[key]}, identified {value}")
    for case in required:
        if not _durations(trial["results"].get(case, {}).get("samples_ns")):
            problems.append(f"{name}: no valid samples for {case}")
    threads = [entry for entry in trial["concurrency"] if entry["mode"] == "sync-threads"]
    for workers in WORKERS:
        entries = [entry for entry in threads if entry["concurrency"] == workers]
        if len(entries) != 1 or not all(
            _durations(entry["round_wall"]["samples_ns"])
            and entry["queries_per_round"] == QUERIES_PER_WORKER * workers
            and _durations([entry["query_latency"]["stats"][k] for k in ("median_ms", "p95_ms")])
            for entry in entries
        ):
            problems.append(f"{name}: no valid samples for {workers} workers")
    env = meta["environment"]
    if not _durations([meta["ru_maxrss_kb"]]) or not env["os"]:
        problems.append(f"{name}: no memory or operating system recorded")
    if env["python"] != python:
        problems.append(f"{name}: ran on {env['python']}, identified {python}")
    env["loadavg_at_start"][0] + 0.0
    return problems


def trial_problems(
    trials: Mapping[str, list[dict[str, Any]]], plan: Mapping[str, Any]
) -> list[str]:
    problems = []
    if plan["trials"] < MIN_TRIALS:
        problems.append(f"{plan['trials']} trials per driver; at least {MIN_TRIALS} are needed")
    shared: dict[str, set[str]] = {}
    for side in SIDES:
        found = plan["found"][side]
        expected = {
            "module_path": found["module"],
            "version": found["metadata_version"],
            "commit": driver_commit(side, found),
        }
        required = [*CASES, *(PREPARED if plan["prepared_batch"] and side == PYCUBRID else ())]
        numbers = []
        for trial in trials[side]:
            try:
                numbers.append(trial["metadata"]["trial"])
                problems += _one_trial_problems(trial, side, required, expected, found["python"])
                meta, env = trial["metadata"], trial["metadata"]["environment"]
                same = {
                    "server": meta["server"],
                    "seed rows": meta["seed_rows"],
                    "cases": meta["cases"],
                    "transaction policy": meta["transaction_mode"],
                    "Python": env["python"],
                    "CPU": [env["cpu"], env["cpu_count"]],
                    "kernel": env["kernel"],
                }
            except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
                problems.append(f"{side}: a trial file is incomplete: {exc!r}")
                continue
            for key, value in same.items():
                shared.setdefault(key, set()).add(json.dumps(value, sort_keys=True))
        if sorted(numbers, key=str) != sorted(range(1, plan["trials"] + 1), key=str):
            problems.append(f"{side}: trials {numbers}, expected 1 to {plan['trials']}")
    problems.extend(
        f"trials do not share one {key}" for key, seen in shared.items() if len(seen) > 1
    )
    return problems


def _side(samples: list[float], medians: list[float], case: str) -> dict[str, Any]:
    summary: dict[str, Any] = stats.describe(samples)
    count, unit = stats.units(case)
    summary["throughput_at_median"] = count / (summary["median"] / 1000)
    summary["throughput_unit"] = unit
    summary["trial_median_range"] = [min(medians), max(medians)]
    return summary


def _pair(trials: Mapping[str, list[dict[str, Any]]], ours: str, official: str) -> dict[str, Any]:
    a, a_medians = stats.metric_samples(trials[PYCUBRID], ours)
    b, b_medians = stats.metric_samples(trials[CUBRIDDB], official)
    left, right = _side(a, a_medians, ours), _side(b, b_medians, official)
    return {
        PYCUBRID: left,
        CUBRIDDB: right,
        "time_ratio": left["median"] / right["median"],
        "trial_medians_overlap": stats.ranges_overlap(
            left["trial_median_range"], right["trial_median_range"]
        ),
    }


def build_report(run_dir: Path) -> dict[str, Any]:
    plan = load_plan(run_dir)
    problems = identity_problems(
        plan["found"], plan["expected"][PYCUBRID], plan["expected"][CUBRIDDB]
    )
    trials = load_trials(run_dir)
    problems += trial_problems(trials, plan)
    if problems:
        raise NotMeasured(sorted(set(problems)))

    # The harness reads the load average after its last case, whatever the key says.
    loads = [t["metadata"]["environment"]["loadavg_at_start"][0] for s in SIDES for t in trials[s]]
    concurrency = {}
    for workers in WORKERS:
        sides = {s: stats.conc_samples(trials[s], "sync-threads", workers) for s in SIDES}
        for value in sides.values():
            value.pop("throughput_samples")
        concurrency[str(workers)] = sides | {
            "throughput_ratio": sides[PYCUBRID]["throughput_qps"]["median"]
            / sides[CUBRIDDB]["throughput_qps"]["median"],
            "trial_medians_overlap": stats.ranges_overlap(
                sides[PYCUBRID]["trial_median_qps"], sides[CUBRIDDB]["trial_median_qps"]
            ),
        }
    return {
        "status": "measured",
        "comparison": "pycubrid vs CUBRIDdb",
        "trials_per_driver": plan["trials"],
        "drivers": plan["found"],
        "server_build": plan["found"][PYCUBRID]["server_build"],
        "environment": trials[PYCUBRID][0]["metadata"]["environment"],
        "load_average_range": [min(loads), max(loads)],
        "cases": {case: _pair(trials, case, case) for case in CASES},
        "prepared_batch": {
            ours: _pair(trials, ours, official) for ours, official in PREPARED.items()
        }
        if plan["prepared_batch"]
        else {},
        "concurrency": concurrency,
        "peak_rss_kb": {s: [t["metadata"]["ru_maxrss_kb"] for t in trials[s]] for s in SIDES},
        "excluded": [{"case": case, "reason": reason} for case, reason in EXCLUDED],
        "raw_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((run_dir / "raw").glob("*.json"))
        },
    }


def _latency_table(pairs: Mapping[str, Mapping[str, Any]], names: Mapping[str, str]) -> list[str]:
    lines = [
        "| Case | pycubrid median ms | CUBRIDdb median ms | time ratio | trial medians: pycubrid |"
        " trial medians: CUBRIDdb | ranges overlap | p95 ms (both) | IQR ms (both) |",
        "|---|---:|---:|---:|---|---|---|---|---|",
    ]
    for case, pair in pairs.items():
        a, b = pair[PYCUBRID], pair[CUBRIDDB]
        ranges = ["{:,.3f}-{:,.3f}".format(*side["trial_median_range"]) for side in (a, b)]
        lines.append(
            f"| {names[case]} | {a['median']:,.3f} | {b['median']:,.3f} | "
            f"{pair['time_ratio']:.2f} | {ranges[0]} | {ranges[1]} | "
            f"{'yes' if pair['trial_medians_overlap'] else 'no'} | "
            f"{a['p95']:,.3f} / {b['p95']:,.3f} | {a['iqr']:,.3f} / {b['iqr']:,.3f} |"
        )
    return lines


def render(report: Mapping[str, Any]) -> str:
    if report["status"] != "measured":
        return "\n".join(
            [
                "# pycubrid vs CUBRIDdb: not measured",
                "",
                "No comparison was made. Reasons:",
                "",
                *(f"- {p}" for p in report["problems"]),
                "",
            ]
        )
    ours, official = report["drivers"][PYCUBRID], report["drivers"][CUBRIDDB]
    env, build = report["environment"], official["build"]
    source = f"commit `{ours['commit']}`" if ours["commit"] else "package index"
    lines = [
        "# pycubrid vs CUBRIDdb",
        "",
        "Generated by `scripts/official_driver_comparison.py` from `raw/`.",
        "",
        f"- **pycubrid:** {ours['version']} ({source})",
        f"- **CUBRIDdb:** `{build['ref']}`, commit `{build['commit']}`,"
        f" CCI `{build['cci_commit']}`,"
        f" {build['compiler']}",
        f"- **CUBRIDdb build:** CCI build type `{build['cci_build_type']}`; compiler flags found in"
        f" the extension: {'; '.join(f'`{flags}`' for flags in build['compiler_flags'])}",
        f"- **Server:** CUBRID {report['server_build']}",
        f"- **Client:** {env['python']}, {env['cpu']} ({env['cpu_count']} CPUs), {env['os']}",
        f"- **Trials:** {report['trials_per_driver']} per driver, one process each, order"
        " alternated; 1-minute load average at the end of a trial {:.1f}-{:.1f}".format(
            *report["load_average_range"]
        ),
        "",
        "Times are per operation, with the samples of all trials pooled. A time ratio above 1 means"
        " pycubrid took longer. The trial medians show how much repeated runs differ: when the two"
        " ranges overlap, this run does not separate the drivers in that case.",
        "",
        "## Latency",
        "",
        *_latency_table(report["cases"], CASES),
    ]
    if report["prepared_batch"]:
        names = {k: f"{CASES[v]}, pycubrid `prepared=True`" for k, v in PREPARED.items()}
        lines += [
            "",
            "## Opt-in prepared batch",
            "",
            "pycubrid sends one PREPARE and one array request. CUBRIDdb prepares once and executes"
            " each row. The table above has pycubrid's default path, which sends the rows as SQL"
            " text.",
            "",
            *_latency_table(report["prepared_batch"], names),
        ]
    lines += [
        "",
        "## Throughput with one connection per thread",
        "",
        f"SELECT by primary key, {QUERIES_PER_WORKER} queries per thread and round.",
        "",
        "| Threads | pycubrid queries/s | CUBRIDdb queries/s | throughput ratio |"
        " trial medians overlap | query p95 ms (both) |",
        "|---:|---:|---:|---:|---|---|",
    ]
    for workers, pair in report["concurrency"].items():
        a, b = pair[PYCUBRID], pair[CUBRIDDB]
        lines.append(
            f"| {workers} | {a['throughput_qps']['median']:,.0f} | "
            f"{b['throughput_qps']['median']:,.0f} | {pair['throughput_ratio']:.2f} | "
            f"{'yes' if pair['trial_medians_overlap'] else 'no'} | "
            f"{a['query_p95_ms_median_of_trials']:.3f} / {b['query_p95_ms_median_of_trials']:.3f} |"
        )
    memory = {
        side: f"{min(kb) / 1024:.0f}-{max(kb) / 1024:.0f}"
        for side, kb in report["peak_rss_kb"].items()
    }
    lines += [
        "",
        "## Peak process memory",
        "",
        "Highest resident memory of the benchmark process at the end of a trial, all cases"
        f" included: pycubrid {memory[PYCUBRID]} MiB, CUBRIDdb {memory[CUBRIDDB]} MiB."
        " pycubrid also runs the fetch size and asyncio cases, so the two are not a like-for-like"
        " comparison.",
        "",
        "## Not compared",
        "",
        *(f"- **{e['case']}:** {e['reason']}." for e in report["excluded"]),
        "",
    ]
    return "\n".join(lines)


def write_report(run_dir: Path) -> int:
    try:
        report = build_report(run_dir)
    except NotMeasured as exc:
        report = {
            "status": "not_measured",
            "comparison": "pycubrid vs CUBRIDdb",
            "problems": exc.problems,
        }
    derived = run_dir / "derived"
    derived.mkdir(exist_ok=True)
    (derived / "comparison.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    (derived / "comparison.md").write_text(render(report), encoding="utf-8")
    for problem in report.get("problems", []):
        sys.stderr.write(f"NOT MEASURED: {problem}\n")
    print(f"{report['status']}: {derived / 'comparison.md'}")
    return 0 if report["status"] == "measured" else 1


# ------------------------------------------------------------------------------ run


def _harness(python: str, side: str, server: Mapping[str, Any], *extra: str) -> list[str]:
    return [
        python,
        "-I",
        str(HARNESS),
        "--driver",
        side,
        "--label",
        side,
        "--host",
        server["host"],
        "--port",
        str(server["port"]),
        "--db",
        server["db"],
        "--user",
        server["user"],
        "--password",
        server["password"],
        *extra,
    ]


def cmd_run(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    if out_dir.exists():
        sys.stderr.write(f"ERROR: {out_dir} already exists; runs are immutable\n")
        return 2
    if not COMMIT.fullmatch(args.cubriddb_commit):
        sys.stderr.write("ERROR: --cubriddb-commit must be a full 40-hex commit\n")
        return 2
    server = {
        "host": args.host,
        "port": args.port,
        "db": args.db,
        "user": args.user,
        "password": args.password,
    }
    pythons = {PYCUBRID: args.pycubrid_python, CUBRIDDB: args.cubriddb_python}
    # Nothing is written until both drivers are known: a refused comparison leaves no run behind.
    # The container comes first, so that no other server on that port is sent the password.
    try:
        image, image_id = container_image(args.cubrid_container, args.host, args.port)
        found = {side: probe(pythons[side], side, server) for side in SIDES}
        problems = identity_problems(found, args.pycubrid, args.cubriddb_commit)
        if args.trials < MIN_TRIALS:
            problems.append(f"--trials must be at least {MIN_TRIALS}")
        if problems:
            raise NotMeasured(problems)
    except NotMeasured as exc:
        for problem in exc.problems:
            sys.stderr.write(f"NOT MEASURED: {problem}\n")
        return 1

    raw = out_dir / "raw"
    raw.mkdir(parents=True)
    plan = {
        "found": found,
        "found_after": None,
        "trials": args.trials,
        "prepared_batch": args.prepared_batch,
        "expected": {PYCUBRID: args.pycubrid, CUBRIDDB: args.cubriddb_commit},
    }
    (raw / "drivers.json").write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")

    commits = {side: driver_commit(side, found[side]) for side in SIDES}
    failed = False
    try:
        for trial in range(1, args.trials + 1):
            # Alternate who goes first, so slow drift on the host is spread over both.
            for side in SIDES if trial % 2 else reversed(SIDES):
                output = raw / f"{side}_t{trial}.json"
                extra = [
                    "--trial",
                    str(trial),
                    "--driver-commit",
                    commits[side],
                    "--output",
                    str(output),
                ]
                if args.prepared_batch and side == PYCUBRID:
                    extra.append("--prepared-batch")
                if subprocess.run(_harness(pythons[side], side, server, *extra)).returncode != 0:
                    sys.stderr.write(f"{side} trial {trial} failed\n")
                    if output.exists():
                        # It can be complete, and a later report must not take it for a success.
                        output.rename(output.with_suffix(".failed"))
                    failed = True
                    break
            if failed:
                break
    finally:
        subprocess.run(_harness(pythons[PYCUBRID], PYCUBRID, server, "--drop-tables"), check=False)
    # A trial records the path and version it loaded, not the build, so look at the builds again.
    # The image's digest is read next, so its tag must still be what the container runs.
    try:
        _, id_after = container_image(args.cubrid_container, args.host, args.port)
        if id_after != image_id:
            raise NotMeasured(["the container runs another image than before the trials"])
        plan["found_after"] = {side: probe(pythons[side], side, server) for side in SIDES}
    except NotMeasured as exc:
        plan["found_after"] = {"problems": exc.problems}
    (raw / "drivers.json").write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")

    _write_run_yaml(args, out_dir, found, image)
    return write_report(out_dir)


def recorded_command(args: argparse.Namespace) -> str:
    """The ``run`` command of this run, without the password."""
    command = ["python", "scripts/official_driver_comparison.py", "run"]
    for key, value in vars(args).items():
        if key == "command" or value is None or value is False or value == "":
            continue
        command.append("--" + key.replace("_", "-"))
        if value is not True:
            command.append("<password>" if key == "password" else str(value))
    return shlex.join(command)


def _memory_gb() -> float | None:
    try:
        text = Path("/proc/meminfo").read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"^MemTotal:\s+(\d+) kB", text, re.MULTILINE)
    return round(int(match[1]) / 1024**2, 1) if match else None


def _top_level(run_yaml: str) -> dict[str, str]:
    fields = re.findall(r"^(\w+): (.+)$", run_yaml, re.MULTILINE)
    return {k: json.loads(v) if v.startswith('"') else v for k, v in fields}


def _measured(run_dir: Path) -> bool:
    try:
        report = json.loads((run_dir / "derived" / "comparison.json").read_text(encoding="utf-8"))
        return bool(report["status"] == "measured")
    except (OSError, ValueError, KeyError, TypeError):
        return False


def lifecycle(out_dir: Path, group: str, software: Mapping[str, str]) -> dict[str, str | None]:
    """The first measured run of a comparable group is its baseline; later ones are candidates.

    A later run with the same drivers repeats the baseline condition, so its arm stays baseline.
    """
    for path in sorted(out_dir.parent.glob("*/run.yaml")):
        if path.parent == out_dir:
            continue
        text = path.read_text(encoding="utf-8")
        fields = _top_level(text)
        if (
            fields.get("comparable_group") == group
            and fields.get("role") == "baseline"
            and _measured(path.parent)
        ):
            drivers = {k: v for k, v in software.items() if not k.startswith("benchmark_")}
            repeat = all(f'  {key}: "{value}"\n' in text for key, value in drivers.items())
            arm = "baseline" if repeat else "candidate"
            return {"role": "candidate", "arm": arm, "compares_to": fields["run_id"]}
    return {"role": "baseline", "arm": "baseline", "compares_to": None}


def _write_run_yaml(
    args: argparse.Namespace, out_dir: Path, found: Mapping[str, Any], image: str
) -> None:
    capture = argparse.Namespace(
        fixed_host=args.fixed_host,
        cubrid_image=image,
        cubrid_host=args.host,
        cubrid_port=args.port,
        cubrid_db=args.db,
        scenario="official-driver-comparison",
        workload_revision="1",
        schema="bench797_rows",
        data_count=10_000,
        transaction_policy="autocommit off, explicit commit per write",
        measurement_protocol="driver_baseline_bench.py, verified, drivers alternated",
    )
    identity = run_provenance.capture_identity(capture, {})
    if args.shared_host:
        # Nothing shows that another run had the same machine, so this run is a group of its own.
        identity["host_class"] = f"shared:{args.shared_host}:{out_dir.name}"
    identity["cubrid_build"] = found[PYCUBRID]["server_build"]
    identity["python"] = found[PYCUBRID]["python"]
    build = found[CUBRIDDB]["build"]
    now = datetime.now(timezone.utc).replace(microsecond=0)
    software = {
        "benchmark_source_sha": run_provenance._source_sha(),
        "benchmark_source_dirty": run_provenance._source_dirty(),
        "pycubrid": found[PYCUBRID]["version"],
        "pycubrid_source_commit": found[PYCUBRID]["commit"] or "package index",
        "cubriddb_ref": build["ref"],
        "cubriddb_commit": build["commit"],
        "cubriddb_cci_commit": build["cci_commit"],
        "cubriddb_compiler": build["compiler"],
        "cubriddb_cci_build_type": build["cci_build_type"],
        "cubriddb_extension_sha256": build["extension_sha256"],
    }
    group = run_provenance.derive_comparable_group(identity)
    text = run_provenance.render_run_yaml(
        run_id=out_dir.name,
        date=now.isoformat().replace("+00:00", "Z"),
        label=out_dir.name,
        identity=identity,
        notes=args.notes,
        software=software,
        host={"hostname": platform.node(), "memory_gb": _memory_gb()},
        measurement={
            "trials_per_driver": args.trials,
            "prepared_batch": args.prepared_batch,
            "command": recorded_command(args),
        },
        **lifecycle(out_dir, group, software),
    )
    (out_dir / "run.yaml").write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="measure both drivers into a new run folder")
    run.add_argument("--pycubrid-python", required=True)
    run.add_argument("--pycubrid", required=True, help="expected release, or full source commit")
    run.add_argument("--cubriddb-python", required=True)
    run.add_argument("--cubriddb-commit", required=True, help="expected cubrid-python commit")
    run.add_argument("--cubrid-container", required=True, help="local container that serves CUBRID")
    run.add_argument("--out-dir", required=True)
    run.add_argument("--trials", type=int, default=5)
    run.add_argument(
        "--prepared-batch",
        action="store_true",
        help="add pycubrid's executemany(..., prepared=True) as its own table",
    )
    run.add_argument("--host", default="127.0.0.1", help="loopback address, not a name")
    run.add_argument("--port", type=int, default=33000)
    run.add_argument("--db", default="testdb")
    run.add_argument("--user", default="dba")
    run.add_argument("--password", default="")
    machine = run.add_mutually_exclusive_group()
    machine.add_argument(
        "--fixed-host", default=None, help="operator's name for a dedicated machine"
    )
    machine.add_argument(
        "--shared-host",
        default=None,
        help="kind of a shared or temporary machine; the run is then comparable with no other run",
    )
    run.add_argument("--notes", default="")
    report = sub.add_parser("report", help="rebuild derived/ from an existing run folder")
    report.add_argument("run_dir")
    args = parser.parse_args(argv)
    return cmd_run(args) if args.command == "run" else write_report(Path(args.run_dir))


if __name__ == "__main__":
    raise SystemExit(main())
