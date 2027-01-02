# AGENTS.md

Project knowledge base for AI coding agents.

## Rules that always apply

This is the short form. The guides in the next section have the full rules, and they win if the two differ.

- Make one focused change. Before you start, check current `main`, the issue, its assignee and open pull requests. Do not take over claimed work.
- An existing `good first issue` is for people, including people who direct an AI agent. An agent that works on its own must not claim, comment on, label, implement or close one.
- An agent that works on its own starts only on an issue that a maintainer explicitly authorized for it.
- In work that a maintainer directs, a new public interface, runtime dependency or supported version needs a recorded maintainer decision before you implement it. People outside the project may propose one in a pull request without asking first.
- Merge only when a maintainer tells you to. Never merge a release pull request, push a tag, publish, or change a version by hand.
- Library code, public APIs, CI and publish workflows, and release notes need an independent review before a merge.
- Do not weaken CI, security checks or branch protection, and do not skip a test to hide a failure.
- Never report a test, review or approval that did not happen. Say what you did not run, and what an AI agent did.
- Answer every review comment before a merge, including comments from bots.
- Pull request titles are `type: description` or `type(scope): description`, without an issue number or a final period.
- Write issues, pull requests and comments in plain English for a reader who does not know the work. Explain internal names and numbers.
- Report a vulnerability privately, as [SECURITY.md](SECURITY.md) says, never in a public issue or pull request.

## Guides to open for your task

Your tool loads this file but not the guides. Open the guide before you do that kind of work; its rules are as binding as the ones here.

| When you | Read first |
|---|---|
| Open, change, review or merge a pull request | [Pull request guide](docs/agents/pull-requests.md) |
| File, check, triage or label an issue | [Issue guide](docs/agents/issues.md) |
| Add or compare an experiment or a run | [Experiment guide](docs/agents/experiments.md) |
| Write issue, pull request, review or documentation text, or code comments | [Writing guide](docs/agents/writing.md) |
| Work without a person directing each step | [Autonomous work guide](docs/agents/autonomous-work.md) |

## Project Overview

**cubrid-benchmark** is a regression laboratory for the CUBRID Python stack. It makes
reproducible, same-server measurements of pycubrid and sqlalchemy-cubrid (raw driver, Core, ORM),
with CUBRIDdb (the C-extension driver) as a same-server reference. The goal is regression avoidance
and controlled experiments, not a race against another database engine, and not a requirement
that pycubrid beat CUBRIDdb everywhere.

- **Maintained track**: Python 3.11+ (pinned releases in `python/constraints-current.txt`; cells in
  `python/lanes.json`), CUBRID 10.2–11.4, CUBRID only
- **Historical and research**: cross-database CUBRID vs MySQL results (archived; the code that ran
  MySQL was removed, see `REPRODUCIBILITY.md`), and the "Track B" Go, TypeScript and Rust research
  suites on CUBRID 11.2 (`docker/compose.yml`), run only by the manual `lane=full`
- **CUBRID only**: no maintained command, workflow job, scenario or dependency may start, import or
  contact another database (`tests/test_cubrid_only_lanes.py`)
- **License**: MIT

## Architecture

```mermaid
flowchart TD
    ROOT["cubrid-benchmark/"]

    DOCKER["docker/<br/>compose.yml<br/>CUBRID 11.2 (Track B)"]
    SCHEMA["schema/<br/>cubrid_init.sql, seed.sql"]
    PY["python/<br/>conftest.py, bench_pycubrid.py, bench_pycubrid_extended.py,<br/>bench_sqlalchemy_cubrid.py, lanes.json, constraints-*.txt"]
    GO["go/ (Track B research)"]
    TS["typescript/ (Track B research)"]
    SCRIPTS["scripts/<br/>run_provenance.py, compare_runs.py, regression_evidence.py,<br/>python_lanes.py, normalize_results.py, ..."]
    MAKE["Makefile<br/>make seed, make tier0, make tier1-python, ..."]
    GH[".github/workflows/<br/>bench.yml<br/>PR checks, pinned CUBRID-only lanes, manual full suite"]
    EXP["experiments/<br/>current same-server and historical cross-DB experiments"]
    PRD["PRD.md"]
    AGENTS["AGENTS.md"]
    README["README.md"]
    LICENSE["LICENSE"]
    GITIGNORE[".gitignore"]

    ROOT --> DOCKER
    ROOT --> SCHEMA
    ROOT --> PY
    ROOT --> GO
    ROOT --> TS
    ROOT --> SCRIPTS
    ROOT --> MAKE
    ROOT --> GH
    ROOT --> EXP
    ROOT --> PRD
    ROOT --> AGENTS
    ROOT --> README
    ROOT --> LICENSE
    ROOT --> GITIGNORE
```

## Module Responsibilities

| Module | Role |
|--------|------|
| `docker/compose.yml` | CUBRID 11.2 stack for the Track B suites and `make all` |
| `schema/` | Create tables and seed deterministic data (`make seed`) |
| `python/` | pytest-benchmark based benchmarks for pycubrid and sqlalchemy-cubrid on CUBRID |
| `go/` | Track B research: `go test -bench` benchmarks for cubrid-go |
| `typescript/` | Track B research: vitest/tinybench benchmarks for cubrid-client |
| `docs/WORKLOADS.md` | Contracts of every maintained Python workload |
| `experiments/` | Self-contained experiment folders with metadata, raw data, and reports |
| `scripts/normalize_results.py` | Parse pytest-benchmark JSON, Go benchstat, tinybench output → unified JSON |
| `Makefile` | Orchestrate benchmark tiers and database lifecycle |
| `.github/workflows/bench.yml` | PR checks, weekly CUBRID-only representative lane, manual full suite (see `RUNBOOK.md`) |

## Development

### Prerequisites (maintained CUBRID-only track)

This container is for measurements. To only check how CUBRID behaves, use `make try`
(see "Try it on a real CUBRID" below). Both use port 33000, so stop one before you start the other:
`docker stop cubrid-bench-114` and later `docker start cubrid-bench-114`, or `make docker-down`.

```bash
docker run -d --name cubrid-bench-114 -e CUBRID_DB=benchdb -p 33000:33000 cubrid/cubrid:11.4
uv venv -p 3.12 .venv && . .venv/bin/activate && uv pip install -r requirements-dev.txt
python scripts/wait_for_cubrid.py --timeout 180
make seed
```

### Key Commands

```bash
make tier0                    # CUBRID-only Python functional smoke
make tier1-python             # pycubrid Tier 1 (verified rows)
make tier1-python-extended    # extended pycubrid workloads (docs/WORKLOADS.md)
make tier2-python             # SQLAlchemy Core/ORM workloads (set CUBRID_ORM_DSN)
make bench-verify             # two back-to-back Tier 1 runs and their drift
pytest tests -q               # offline tests and workflow policy
# Track B research (needs `make up`)
make tier0-ts tier1-ts tier1-ts-extended tier0-go tier1-go tier1-go-extended tier0-rust tier1-rust
make all                      # Python tiers plus the TypeScript and Go suites (not Rust)
make clean                    # Stop the compose stack, remove volumes
```

### Running Individual Benchmarks

```bash
# Python (maintained)
cd python && pytest bench_pycubrid.py --benchmark-json=../results/python_tier1.json -v

# Go (Track B)
cd go && go test -v -bench 'BenchmarkCubridSelectByPK$' -benchtime 5x ./...

# TypeScript (Track B)
cd typescript && npm ci && npm run tier1
```

## Try it on a real CUBRID

Before you change a workload, its SQL or how rows are verified, reproduce the current behavior on a real server. Run the same thing again after the change.

```bash
make try                             # start CUBRID in Docker and wait for it
make csql SQL="SELECT VERSION()"     # run one statement; without SQL it opens the shell
```

Reproduce with the smallest affected workload, and use `make csql` to look at the data. This server is for checking behavior, not for published measurements; those follow [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

- If a command fails, for example because port 33000 is taken, stop and report it. Do not test another server instead.
- Start both runs from the same data: use tables of your own, and recreate them in between. Check first which tables your run drops or rewrites, because the database may already hold the person's tables.
- Show the person you work with the command, the CUBRID version and both results, and suggest that they run it themselves.
- While the server is running, also try the cases next to your change: NULL, empty and Korean values, the smallest and largest values, and a second run on the same connection. For a problem outside your task, follow "Report problems you find along the way" below.
- If Docker is not available, say that this was not run. Offline tests do not replace it.
- Changes to documentation only do not need it.
- When both runs are done, `make docker-down` stops CUBRID and keeps the data. If CUBRID was already running before you started, leave it running. Do not delete the container unless the person asks: the data may be theirs.

## Report problems you find along the way

When you find a problem outside your current task, do not fix it in the same pull request, and do not leave it only in the chat. Reproduce it on a real CUBRID, then file an issue in the repository whose code or documentation must change.

1. **Ask once, before the first issue.** Ask the person you work with whether you may file the problems you find in this task as issues from their account. A yes covers the whole task. If they already asked you to file issues, do not ask again.
2. **Reproduce it on a real server.** Use the commands in "Try it on a real CUBRID", and run the reproduction twice, each time from fresh tables of your own.
3. **Search for duplicates.** Look at open and closed issues and pull requests, including merged ones. If it is already open, show the person that link instead. If a fixed problem is back, file a new issue that links the old one.
4. **File it and show the link.** Give a minimal reproduction, the expected and actual results, and the CUBRID, language runtime and driver versions you used. Say that an AI agent found it and that it was reproduced on a real server.

Show a draft instead of filing when the person has not said yes, when you could not run CUBRID, or when the two runs differ. Mark what you did not run as "not verified". If nobody can answer, put the draft in your final report.

- Worth an issue: a bug, documentation that does not match the real behavior, or something that works differently on a supported CUBRID version. Style preferences, guesses and general refactoring ideas are not.
- When the cause is in CUBRID itself or in another project outside cubrid-lab, show the person a draft instead of filing it. Those projects have their own process.
- File at most three issues per task, the ones that affect users most. List the others in your final report.
- Never put a vulnerability in a public issue, including a server crash or a way around a safety check; follow [SECURITY.md](SECURITY.md).
- Leave out passwords, connection details, and private code or data.

## Verify before you claim

"Reproduced", "fixed" and "works" need output from a real CUBRID in the current task. Reading the code or passing offline tests is not enough for a claim about database behavior.

When reviewing issue difficulty (`difficulty: beginner`, `difficulty: intermediate`, or `difficulty: advanced`), follow the [issue guide](docs/agents/issues.md); difficulty depends on evidence, not size. Leave it unset when evidence is insufficient, and never relabel newcomer-reserved issues as an autonomous agent.

### Check an issue

Someone other than the finder should do this: another person, or an agent in a new session.

1. **Use only what the issue says.** Run its reproduction on fresh tables. If you need a step that is not written there, note it.
2. **Find where it goes wrong.** Read the SQL that the workload sends. If it does not match the intended operation, the cause is the workload. If it does, run it with the driver alone and with `make csql`. If those results are right, look at how the workload checks them. First check that the script and `make csql` use the same server and database: `make csql` ignores settings such as `CUBRID_PORT`.
3. **Check what is expected.** Compare with this repository's documentation and with a supported CUBRID version. A documented limit is not a bug.
4. **Give one result:** reproduced, not reproduced, or not enough information, with the evidence below. Comment on the issue only if the person agreed. For an existing `good first issue`, give the result to the person instead.

A maintainer decides what happens next. Do not close, relabel or prioritize the issue because of your result.

### Check a fix

- Show that the new test fails without the fix and passes with it. Run both.
- Write the value, commit, and read it back on a new connection.
- Cause the error once, then show that the same connection still works after a rollback.
- Run the cases next to the change again, not only the one from the issue.

### Evidence

Give the commit, the exact commands, the output of `SELECT VERSION()`, the package versions, and the output of both runs. Copy the output as it is. You may cut it with `...`, and you must remove passwords and private data. For anything that you did not run, write "not verified" and why.

## Code Conventions

### Style
- Python: Ruff, line length 100 (`pyproject.toml` targets py310 so the archival pycubrid 1.0.0
  lane still parses; maintained lanes run 3.11+)
- Go: gofmt, Go 1.21+
- TypeScript: ESLint + Prettier, Node.js 18+

### Benchmark Naming Convention

```
bench_{operation}_{scale}_{variant}

Examples:
  bench_insert_10k_sequential
  bench_select_10k_by_pk
  bench_update_1k_where_indexed
  bench_delete_1k_sequential
```

### Result JSON Schema

```json
{
  "name": "insert_10k_sequential",
  "unit": "ops/sec",
  "value": 12345.67,
  "range": "± 2.3%",
  "extra": "language=python driver=pycubrid db=cubrid tier=1"
}
```

## Benchmark Tiers

Exact contracts of the Python workloads are in `docs/WORKLOADS.md`; the lists below are the
general tier definitions.

### Tier 0 — Functional (PR gate)
- Connect to DB
- CREATE TABLE
- INSERT 1 row
- SELECT 1 row
- UPDATE 1 row
- DELETE 1 row
- DROP TABLE

### Tier 1 — Driver Throughput (weekly pinned lane)
- INSERT 10K rows (sequential)
- SELECT 10K rows (by PK)
- SELECT 10K rows (full scan)
- UPDATE 1K rows (WHERE indexed)
- DELETE 1K rows (sequential)
- Extended: connect/query/close, parameterized execute loop, executemany literal batch,
  opt-in executemany(prepared=True), 4-thread lookups

### Tier 2 — SQLAlchemy (manual)
- ORM single-row CRUD, ORM bulk inserts, ORM select vs text() select
- Not equivalent pairs: each records its actual SQL shape

### Tier 3 — Concurrency (planned)
- 10 / 50 / 100 parallel connections
- Mixed read/write workload
- Connection pool efficiency

### Tier 4 — Soak/Leak (planned)
- 1-hour continuous load
- Memory usage tracking
- Connection leak detection

## Database Connection Info

| Database | Host | Port | Database | User | Password |
|----------|------|------|----------|------|----------|
| CUBRID | localhost | 33000 | benchdb | dba | (empty) |

## Comparison Methodology

1. Same CUBRID server, schema, seed data and operations; the measured `comparison_identity` must
   match (`REPRODUCIBILITY.md`, "Measured comparison identity")
2. Warm-up rounds excluded; setup and verification outside the timed region
3. Report medians and spread; observed percentiles only with enough samples
4. A regression claim needs at least 3 independent runs per side (`scripts/regression_evidence.py`);
   pedantic rounds inside one run are not independent runs
5. Results within ±5% are equivalent

## CI/CD

### Workflow lanes (`bench.yml`)
- PR / push to `main` (code paths only): offline tests, workflow policy, CUBRID-only Tier 0 and
  verified Tier 1 without timing. Never a throughput gate.
- Weekly schedule and `workflow_dispatch lane=representative|release|archival`: pinned
  CUBRID-only lanes (`plan` → `pinned` → `pinned-manifest`; cells in `python/lanes.json`, pins in
  `python/constraints-current.txt`). Each cell verifies its installs and then runs Tier 0,
  pycubrid Tier 1, provenance capture and a report-only comparison.
- `workflow_dispatch lane=full`: legacy cross-language suite, manual only; it publishes to
  GitHub Pages.
- Every job has a timeout, actions are SHA-pinned, and no lane opens issues. See `RUNBOOK.md`.

## Anti-Patterns
- No hardcoded absolute performance expectations (hardware varies)
- No cross-language ranking (apples vs oranges)
- No benchmark results in committed files outside `experiments/**/runs/**` (raw data as evidence is allowed in experiment run folders)
- No `time.Sleep` in benchmarks (use proper warm-up)

## Project Context — Performance Loop System

> This repo is the **measurement backbone** of the Performance Loop.

### Role

cubrid-benchmark provides the **before/after evidence** that proves the Performance Loop works.
All optimization work in pycubrid and sqlalchemy-cubrid must be validated here.

### Related Issues (historical planning, 2026-03)

| Issue | Phase | Priority |
|-------|-------|----------|
| #7 Record baseline benchmarks (BASELINE.md) | R0 | Must-Have |
| #8 Add Tier 2 ORM benchmark scenarios | R1 | Must-Have |
| #9 Document benchmark reproducibility policy | R1 | Must-Have |
| #10 Complete regression detection compare script | R5 | Must-Have |
| #11 Evidence pack (before/after charts, demo) | R6 | Must-Have |
| #6 Benchmark runbook and reproducibility controls | R1 | Must-Have |
| #1 Add Rust benchmark | R4 | Nice-to-Have |

### Current focus

- Same-server regressions of pinned pycubrid and sqlalchemy-cubrid releases and source revisions
  (`python/lanes.json`), with CUBRIDdb as a same-server reference in experiments.
- The 2026-03 cross-database observations (for example "Python: CUBRID 4.5–6× slower than
  MySQL") are **historical**. They mixed DBMS and driver differences, are not optimization
  targets, and live only in `experiments/baseline-multilang` and
  `experiments/benchforge-pycubrid-vs-pymysql`.
