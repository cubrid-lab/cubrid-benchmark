# AGENTS.md

## Pull request preparation and writing

- Before starting, verify the repository's current default branch (`main`), the owning issue/assignee, and existing open or recently merged PRs. Keep one coherent, independently reviewable change; coordinate overlap instead of duplicating work or rewriting a contributor's branch.
- Open ready PRs against the current default branch. A maintainer-approved release/backport or other integration branch is an explicit, documented exception. If work depends on an unmerged PR, keep it local or draft, name the prerequisite, and rebuild/rebase on the updated target after it merges (including squash merges); check the actual diff and rerun applicable final-head checks before requesting review.
- Follow this repository's existing PR title convention. Describe the concrete behavior or outcome in plain English, not a vague update, internal task ID, unexplained acronym, or agent narration.
- Write a concise, self-contained body: problem and before/after behavior, why the approach is needed, focused changes and non-goals, related issue/acceptance criteria and dependencies, and user-facing compatibility/risk when relevant. Use a closing keyword only when the change actually completes its linked issue.
- Report commands actually run, observed results (including failures/skips), applicable versions and final-head CI links; identify unrun checks and remaining limitations. Distinguish offline/mock checks from real system evidence. Never invent test, review, or approval results, or mark pending work complete. Disclose material agent involvement and actual human verification without generated boilerplate.
- For feature proposals, claimed gaps or significant design changes, separate observed behavior from inference. Test the strongest plausible existing alternative or counterexample, using the actual supported environment for environment-dependent claims where feasible. Prefer the least new contract; stop implementation and correct the issue if its premise is disproved.
- For maintainer-directed changes that add a stable public contract, runtime dependency, or material compatibility/support commitment, record the user need, alternatives, continuing maintenance cost and an explicit local product decision before implementation. Triage or green CI is not product approval; research is not implementation authorization. This does not restrict human-led outside contributors from proposing changes under local contribution rules or add a blanket approval gate for ordinary fixes.
- For a bug fix, include the minimal reproduction and a durable regression check when feasible, or explain why not. Report the environment and classify product, upstream/server or environment limitations; do not hide failures through broad skips or suppressions. For claims about another project, link its evidence as context; keep acceptance, validation and ownership local.
- If adding temporary tooling, identify its purpose, owner, local issue, evidence location and removal/review trigger. Prefer one-off manual execution over permanent CI for one-off work; justify new ongoing CI/test cost. Preserve stable supported tools and existing required checks.
- Before readiness and merge, recheck the base, head, focused diff, dependencies, actual CI/review results and unresolved findings. A skipped/stale/rate-limited bot review is not evidence of review. Preserve the repository's existing CI, security, contributor, independent review and release requirements; this guidance adds no new required check or merge authority.

**Verify the PR on GitHub.** Compare the base selector with the repository's
current default branch and inspect Files changed. With GitHub CLI, use
`gh repo view OWNER/REPO --json defaultBranchRef` and
`gh pr view NUMBER --repo OWNER/REPO --json baseRefName,headRefOid,isDraft`.
If the base differs, stop and confirm the documented exception. If the PR is
a draft or a prerequisite is open, wait. Repeat after retargeting or a new
commit and verify the diff, checks and review on the displayed commit.

## Human-led and bounded autonomous contributions

Human-only and human-directed AI-assisted contributions are equally welcome under the existing unclaimed-work path; no agent tool or tool-specific reviewer is required.

`good first issue` and any newcomer-reserved task are exclusively for human-led contributors, including people who direct AI assistance. Autonomous agents (external or maintainer-operated) must never claim, comment on, edit, assign, relabel, close, implement, submit PRs for, or otherwise take over or bypass existing newcomer-reserved issues. There are no exceptions, even with specific maintainer authorization. Human maintainers manage any newcomer issue lifecycle; agents may discover and report new opportunities without taking ownership or touching existing newcomer-reserved issues.

External or maintainer-operated autonomous agents may participate only on explicitly authorized, narrowly scoped, non-reserved local issues with an accountable human operator and a verified GitHub assignee. Check ownership and overlapping PRs, record acceptance criteria, affected files, non-goals and stop conditions before work, and stop when scope, permission, safety or evidence is uncertain. This is not authorization for other work, workflow privileges, merge or release. Report material agent involvement, actual checks and results, omitted checks, residual risks and the extent of human verification truthfully. No evaluation score or author/self-review replaces applicable CI, independent review or required human approval; a separate agent review may satisfy an existing independent-review requirement only where local policy permits, never a required human approval.

Preserve reproducible benchmark methods, raw evidence, version/context, comparison semantics and actual run counts; no fabricated benchmark numbers. Existing local engineering, testing, security, review and release requirements remain unchanged. Record and review actual evidence from a bounded pilot before expanding autonomous participation.

## PR review outcomes (common decision rules)

Apply the same outcome rules to human-authored and AI-assisted PRs. Review the actual diff, linked issue, compatibility, tests, documentation, safety and risks on the **current head commit**.

- **`APPROVE`** when the reviewed code has no substantive blocking finding. An optional improvement may be suggested in the approval; do not leave a clean external PR at `COMMENT` solely because of non-blocking polish. Re-evaluate if the head changes.
- **`REQUEST_CHANGES`** for a concrete must-fix correctness, regression, test, compatibility, security, safety or policy finding. Point to the affected code and an observable failure/acceptance condition; re-review after a fix.
- **`COMMENT`** for a question, preliminary/undecided review, or a non-decisional note. For a PR authored by the same GitHub account, GitHub self-approval is unavailable: record review findings honestly instead of manufacturing an independent approval.
- **Approval is not CI or workflow authorization.** A code review may be approved before CI finishes, but `action_required`, pending, failed, stale, skipped required checks or a workflow awaiting an external-contributor run authorization are **not** passing CI. The workflow-run authorization is separate from a PR `APPROVE`.
- **Merge only after all applicable gates.** Check required statuses on the final head, unresolved threads, repository-specific integration/security/independent-review requirements, protected paths and the maintainer's explicit merge decision. AI/bot output is advisory, never human approval or executed-test evidence. An approval never waives a release/publishing gate, permits admin bypass of failing checks, or authorizes automatic merging of security/workflow changes.

This section standardizes review **outcomes**, not branch protection, required reviewer counts, contributor reservations, release cadence or project-specific safety gates.

## Organization PR review standard

This repository follows the CUBRID Lab [PR review standard](https://github.com/cubrid-lab/.github/blob/main/docs/PR_REVIEW_STANDARD.md): check the automated review results (CodeRabbit, Greptile and, where enabled, CodeQL) and reply to every review comment, including late ones, before merging; get an independent (agent or human) review for library code, public API, CI/publish workflows and release notes; the author does not approve their own PR. AI and bot findings stay advisory, but each one still gets a reply. The other review rules in this file apply in addition; where one of them asks for less, the standard applies.

## Issue and pull request guidance (cubrid-benchmark)

See the [local contribution guidelines](CONTRIBUTING.md). Issue titles use only a type prefix (`feat:`, `bug:`, `docs:`, etc.), not a required module scope. Describe the human-readable goal or observed defect, relevant evidence and verifiable acceptance criteria. Triage determines validity, duplication, scope, priority and size; PR and commit titles retain the existing Conventional Commits requirements and CI. Avoid personal comments, opaque internal IDs and agent narration.


Project knowledge base for AI coding agents.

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

## Experiment Structure

All benchmark results live under `experiments/`. Each experiment is a self-contained folder
with a fixed definition and one or more immutable runs.

### Directory Layout

```
experiments/
├── _template/                              # Copy this to start a new experiment
│   ├── README.md                           # Report template
│   ├── experiment.yaml                     # Experiment definition
│   └── runs/
│       └── _template/
│           └── run.yaml                    # Run metadata template
├── <experiment-slug>/
│   ├── README.md                           # Rolling report + run history
│   ├── experiment.yaml                     # Fixed experiment definition
│   └── runs/
│       └── <YYYY-MM-DD_label>/             # One folder per execution
│           ├── run.yaml                    # Environment, conditions, comparable_group
│           ├── raw/                        # Raw JSON, CSV — original measurement output
│           ├── derived/                    # summary.json, metrics.csv (optional)
│           └── figures/                    # Charts for this run (optional)
```

### Naming Conventions

- **Experiment slug**: lowercase, hyphenated, descriptive (e.g. `driver-comparison`, `baseline-multilang`)
- **Run ID**: `YYYY-MM-DD_label` (e.g. `2026-03-27_before-optimization`, `2026-04-15_after-parse-int-fix`)
- Run IDs must sort chronologically

### experiment.yaml — Experiment Definition

Defines WHAT is being measured. Fixed for the lifetime of the experiment.

```yaml
id: driver-comparison                       # Must match folder name
title: "pycubrid vs CUBRIDdb"
status: active                              # active | completed | archived
question: "What is the performance gap between pycubrid and CUBRIDdb?"
system_under_test: "pycubrid"
workload:
  name: "tier1"
  schema: default
  dataset: benchmark-default
protocol:
  warmup: "30-50 iterations discarded"
  measurement: "200 iterations, time.perf_counter_ns()"
  iterations: 5
  metrics: [throughput, p50_ms, p95_ms, p99_ms]
repro:
  setup: "docker compose up -d"
  run: "command to reproduce"
```

### run.yaml — Run Metadata

Defines the CONDITIONS of a specific execution. Every run gets one.

```yaml
run_id: "2026-03-27_before-optimization"
date: "2026-03-27T00:00:00Z"
label: "before-optimization"
role: baseline                              # baseline | candidate
compares_to: null                           # run_id of baseline (if role=candidate)
comparable_group: "devbox-i5-4200M-linux5.15-docker-cubrid112"

environment:
  host:
    hostname: "devbox"
    cpu: "Intel Core i5-4200M @ 2.50GHz"
    cores: 4
    memory_gb: 15.3
    os: "Linux"
    kernel: "5.15.0-173-generic"
  software:
    python: "CPython 3.12.8"
    cubrid_server: "11.2"
    docker: "24.0.5"
  drivers:
    pycubrid: "0.5.0"
    cubriddb: "9.3.0.1"
  database:
    name: benchdb
    host: localhost
    port: 33000
    autocommit: false

artifacts:
  raw_dir: raw/
  figures_dir: figures/

notes: ""
```

### Comparable Groups and Before/After Comparisons

The Performance Loop requires before/after evidence: measure → optimize → re-measure.
Comparisons are only valid between runs in the **same comparable group**.

**Rules:**

1. A `comparable_group` is a string identifying: machine + CPU + OS + Docker + DB version
2. Runs with the same `comparable_group` and an identical measured `comparison_identity` can be
   compared directly. `scripts/run_provenance.py capture` measures the identity and derives the
   group; never copy a group string from another run (see `REPRODUCIBILITY.md`, "Measured
   comparison identity")
3. If hardware or DB version changes, start a new comparable group with a new baseline
4. The first run in a group has `role: baseline`. Subsequent runs have `role: candidate` with `compares_to: <baseline-run-id>`.
   `role` is the run's place in that lifecycle. `arm` (`baseline` or `candidate`, default: the role)
   is the condition it measured: a later repeat of the baseline condition is `role: candidate`,
   `arm: baseline` (`run_provenance.py capture --arm baseline`) and counts as a baseline trial.
   A `role: baseline` run is always the baseline arm. Runs without an `arm` key keep their role as arm; an explicit `arm: null` or empty value is rejected.
5. **Never overwrite a run folder** — every execution creates a new immutable run

**Example lifecycle:**

```
runs/
├── 2026-03-27_before-optimization/     # role: baseline
├── 2026-03-28_before-optimization-2/   # role: candidate, arm: baseline (repeat of the baseline condition)
├── 2026-04-10_after-parse-int-fix/     # role: candidate, compares_to: 2026-03-27_before-optimization
├── 2026-04-20_after-dispatch-table/    # role: candidate, compares_to: 2026-03-27_before-optimization
└── 2026-05-01_new-machine-baseline/    # role: baseline (new comparable_group)
```

### Adding a New Experiment

1. Copy `experiments/_template/` to `experiments/<new-slug>/`
2. Fill in `experiment.yaml` with the experiment definition
3. Create first run folder: `runs/YYYY-MM-DD_label/`
4. Fill in `run.yaml` with environment and conditions
5. Place raw data in `raw/`, charts in `figures/`
6. Write results in `README.md` with run history table
7. Add a row to the root `README.md` experiments table

### Adding a New Run to an Existing Experiment

1. Create new run folder: `runs/YYYY-MM-DD_label/`
2. Fill in `run.yaml` — set `compares_to` if this is a candidate run
3. Verify `comparable_group` matches the baseline you're comparing against
4. Place raw data and charts
5. Update experiment `README.md` run history table and conclusion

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
- File at most three issues per task, the ones that affect users most. List the others in your final report.
- Never put a vulnerability in a public issue, including a server crash or a way around a safety check; follow [SECURITY.md](SECURITY.md).
- Leave out passwords, connection details, and private code or data.

## Verify before you claim

"Reproduced", "fixed" and "works" need output from a real CUBRID in the current task. Reading the code or passing offline tests is not enough for a claim about database behavior.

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
- Go: gofmt, Go 1.22 (`go/go.mod`)
- TypeScript: TypeScript 20 / Node.js 20, type check only (`npx tsc --noEmit`); no ESLint or Prettier
  (see the "Validation by language" table in `CONTRIBUTING.md`)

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
  "range": "+/- 2.3%",
  "extra": "language=python tier=1 framework=pytest-benchmark"
}
```

## Development Workflow (cubrid-lab org standard)

Use the same PR review and merge criteria for human work and any AI coding
tool (OpenCode, Codex, Claude Code, ChatGPT, Copilot and others).
There is no tool-specific Oracle/Copilot mandatory approval route.

1. Implement one focused change with tests and affected documentation.
2. Use required GitHub Actions CI checks as the authoritative evidence at the
   final PR head. Local tests and lint are encouraged, not another merge gate.
   Preserve the project's CUBRID functional Tier 0 and relevant benchmark
   validation without substituting timing data for functional correctness.
3. Review correctness, safety, maintainability and benchmark reproducibility.
   Oracle, Copilot and `agent-review` are optional advisory sources.
4. Resolve or disposition findings and have the responsible maintainer decide
   whether to merge after validating required CI and relevant evidence.

**Security-sensitive paths:** changes to `.github/workflows/bench.yml`
(which may write to `gh-pages`) and `scripts/file_regression_issue.py`
(which writes GitHub issues) require explicit review of write permissions
and published output, confirmed by an independent maintainer regardless
of implementation tool. Keep existing release and security controls.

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

## Human-readable communication (all agents)

For this repository, use the human-readable communication rules below.
Here it covers code comments, test names and assertions, benchmark tier
labels, experiment metadata and PR or review claims: say what is measured or
checked, against which baseline, why the check matters and its limits, before
any tier code, issue number or scenario label. This repository's benchmark,
provenance, statistical and CI rules keep precedence; do not change results,
thresholds or hard-coded counts for wording alone. The notes below are the
local application of that rule.

Use this rule for text authored or edited by Codex, Claude Code, OpenCode,
ChatGPT, Copilot, or any other agent. It applies to issues, PRs, reviews,
comments, checklists, status updates, commit summaries, release notes,
documentation, presentations, and other maintainer-facing writing.

- Write for a reader unfamiliar with the underlying script, storyboard,
  automation run, or agent plan. Name the actual project, component,
  action, evidence, and location in ordinary, clear language.
- Never use unexplained internal identifiers as reader-facing labels or
  checklist instructions (for example, `H1, P1, C1, K1, F2` or `A1/B1/R1/R2`).
  Do not substitute `P1`/`P2` for repository priority labels.
- When an internal identifier is necessary for accurate cross-reference,
  **describe the subject first**, then add the identifier in context:
  `benchmark overview (0:20; section 1)`. Use descriptive
  names and timestamps, section titles, or paths wherever practical.
- Use natural, actionable wording. Prefer `Listen to the full narration and
  verify the pronunciation of each project name` to `Maintainer full listen`.
  Avoid compressed task fragments, unexplained acronyms, and generated
  process/status jargon.
- Keep legitimate technical identifiers unchanged in code, tests, structured
  data, logs, specifications, and exact evidence references. Issue numbers,
  filenames, command names, APIs, error codes, and hashes are not prohibited.
  Do not break machine-readable references to improve prose.
- Before publishing, reread the text as a first-time maintainer. It should
  state what happened or needs to happen, why, and where without requiring a
  separate lookup table. Edit an existing editable comment to correct unclear
  wording rather than adding redundant follow-up comments.

This is a local writing convention, not a new CI check, reviewer approval,
or merge gate. Keep existing repository-specific technical and safety rules.

## Repository-specific issue and PR evidence

This repository owns **reproducible performance experiments and their measured datasets**. Issue and PR titles, bodies, ADR/design discussions and release or publication claims must start with **this repository's** affected files and observable behavior. Check experiment.yaml/run.yaml, pinned workloads, repeat runs, machines, SQL queries, and the exact benchmark comparison method. Do not reuse the rationale, issue tracker, implementation plan, test command, supported version claim or release schedule of another CUBRID Lab repository.

Other driver packages or databases may be named as **measured subjects**, never used as proof of results or as a release authority. When an external link represents a real integration, specification or independent comparison, explain why it is needed and distinguish external context from locally tested evidence. Before review, scan the issue/PR title and description, contributor/agent guidance, documentation and published notes for incorrect project names or cross-language tooling. Keep the existing local CI, security and maintainer approval rules unchanged; this is a manual writing check, not an additional CI gate.
