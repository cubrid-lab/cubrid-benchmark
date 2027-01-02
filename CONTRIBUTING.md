# Contributing to cubrid-benchmark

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

**Issue title policy:** use type-only `feat:`, `bug:`, etc. with observable acceptance criteria. PR and commit messages follow local Conventional Commits rules. Separate issue triage from PR CI; see [AGENTS.md](AGENTS.md).

Thank you for your interest in contributing to `cubrid-benchmark`. The maintained track measures
the CUBRID Python stack (pycubrid, sqlalchemy-cubrid, with CUBRIDdb as a same-server reference) on
CUBRID only; see `README.md` for the scope.


## Share improvement ideas and recognize problem discovery

Noticed confusing documentation, onboarding friction, a missing test,
unexpected behavior, or an improvement while using this project? File an
**Improvement Idea** through [New issue](https://github.com/cubrid-lab/cubrid-benchmark/issues/new/choose).
A short observed problem is enough: you do **not** need to know the cause,
design the fix or provide full acceptance criteria to suggest it. Maintainers
triage evidence, duplicates, type, priority and scope before authorizing work.

Check for related issues when practical; keep credentials, sensitive logs,
user data and undisclosed vulnerabilities out of public reports. Proposals
do not bypass the project's existing code ownership, safety, CI or release
rules. A small direct PR needs no additional issue merely for ceremony if
the repository already permits it; check ownership and open PRs first.

When an issue leads to a PR, link the origin and acknowledge a **verified
reporter as a reporter**, distinct from verified code author/co-author
credits. Where the release-note style permits it, use separate
`reported by @handle` wording when useful. Never fabricate reporter
identity or dilute project release-note provenance requirements.

## Run CUBRID locally

You need Docker with Compose v2 and `make`.

```bash
make try                             # start CUBRID, wait for it and run a first query
make csql                            # open CUBRID's SQL shell; ;exit leaves it
make csql SQL="SELECT VERSION()"     # run one statement
make docker-down                     # stop it and keep the data
```

If port 33000 is taken, add `CUBRID_TEST_PORT=33522`, or any free port, to each command.
Tests and examples that connect to this server need the same port in their own setting.
The database is `benchdb`, the user is `dba` and the password is empty.

## Development Setup

### Prerequisites

- Python 3.11+ and [uv](https://docs.astral.sh/uv/) (or `pip`)
- Docker
- Git
- Only for the Track B research suites: Node.js 20, Go 1.22, Rust 1.75

### Installation

```bash
git clone https://github.com/cubrid-lab/cubrid-benchmark.git
cd cubrid-benchmark
uv venv -p 3.12 .venv && . .venv/bin/activate
uv pip install -r requirements-dev.txt   # python/requirements.txt + offline test tools
```

## Running Benchmarks

### Start CUBRID (maintained track)

This container is for measurements. To only check how CUBRID behaves, use `make try`
(see "Run CUBRID locally"). Both use port 33000, so stop one before you start the other:
`docker stop cubrid-bench-114` and later `docker start cubrid-bench-114`, or `make docker-down`.

```bash
docker run -d --name cubrid-bench-114 -e CUBRID_DB=benchdb -p 33000:33000 cubrid/cubrid:11.4
python scripts/wait_for_cubrid.py --timeout 180
make seed
```

Set `CUBRID_PORT` (and `CUBRID_ORM_DSN=cubrid+pycubrid://dba@localhost:<port>/benchdb` for
SQLAlchemy) when you map another port.

### Run the Python benchmarks

```bash
make tier0                                                        # functional smoke
(cd python && pytest bench_pycubrid.py --benchmark-disable -q)    # verified, no timing
make tier1-python                                                 # timed Tier 1
make tier1-python-extended                                        # extended workloads
make tier2-python                                                 # SQLAlchemy Core/ORM
```

What each workload does and what is timed is in `docs/WORKLOADS.md`. A timed command is one
independent trial; follow `REPRODUCIBILITY.md` and `RUNBOOK.md` before reporting a result.

### Run the offline tests

```bash
pytest tests -q
```

### Track B research suites (optional)

They use the CUBRID 11.2 Compose stack:

```bash
make up            # docker compose -f docker/compose.yml up -d + readiness wait
make seed
make tier0-ts tier1-ts tier0-go tier1-go tier0-rust tier1-rust
```

### Cleanup

```bash
docker rm -f cubrid-bench-114
make clean         # only if you started the compose stack
```

## Code Style

**Python** (on the files you change; some older files predate the formatter settings):

```bash
ruff check <changed files>
ruff format --check <changed files>
```

### Validation by language

The maintained track is Python; Track B (TypeScript, Go, Rust) is research code that only the
manual `lane=full` workflow runs. Track B checks are offline smoke checks for the files you
change. They are not pull request gates, and adding one as a gate needs a measured reason (for
example a Track B change that broke the full suite). Passing them says nothing about a real
database run or a performance result.

| Track | Declared | Tested in CI | Offline check before a PR |
| --- | --- | --- | --- |
| Python (maintained) | 3.11+ (Ruff syntax floor 3.10) | PR checks on 3.12; pinned lanes on 3.11, 3.12 and 3.14; archival lane on 3.10 to 3.12 | `ruff check` and `ruff format --check` on changed files; `pytest tests -q` |
| TypeScript (Track B) | Node.js 20 | full suite only (Node 20) | `cd typescript && npm ci && npx tsc --noEmit` |
| Go (Track B) | Go 1.22 (`go.mod`) | full suite only (Go 1.22) | `cd go && gofmt -l . && go vet ./...` |
| Rust (Track B) | Rust 1.75 (`rust-version`) | full suite only (1.75.0) | `cd rust && cargo fmt --check && cargo check --all-targets` |

**Python versions:** `pyproject.toml` sets Ruff's `target-version = "py310"` only so the archival
pycubrid 1.0.0 lane, which still runs on Python 3.10, parses. That is a syntax floor, not a
support claim: maintained support is Python 3.11+, verified by the pinned `representative` and
`release` lanes (`python/lanes.json`). The offline tests run on 3.12 in the PR `checks` job.

**Known exclusions:** `go/cmd/benchflow_worker/main.go` is not gofmt-formatted yet, and the
TypeScript suite has no linter, only the type check above. The TypeScript, Go and Rust checks
are not run by any workflow, and `npm ci`, `go vet` and `cargo check` download dependencies the
first time. Database-backed Track B tiers (`make tier0-ts`, `make tier0-go`, `make tier0-rust`)
need the legacy compose stack described above.

## PR review outcomes

Use the same decision labels for every PR, whether human-authored or AI-assisted:

- **`APPROVE`** a reviewed, non-blocking change; optional suggestions can accompany approval instead of delaying it.
- **`REQUEST_CHANGES`** for an actionable must-fix defect, with the affected code and required correction clearly identified.
- **`COMMENT`** when asking a question or when a review is not yet decisive. The author cannot approve their own PR; never imply an AI review is an independent human approval.
- Code approval and GitHub Actions **run approval** are separate. `action_required`, pending, failed or stale required CI checks do not permit merge, even if a code review is approved. Confirm final-head CI, resolved blocking findings, applicable independent/security/integration requirements and the maintainer's merge decision before merging.

See [Pull request guide — PR review outcomes](docs/agents/pull-requests.md#pr-review-outcomes-common-decision-rules). Existing repository-specific branch, release, security and required-review safeguards continue to apply.

This repository also follows the CUBRID Lab [PR review standard](https://github.com/cubrid-lab/.github/blob/main/docs/PR_REVIEW_STANDARD.md): check automated review results and reply to every review comment before merging, get an independent review for library code, public API, CI/publish workflows and release notes, and never approve your own PR. Where another rule in this guide asks for less, the standard applies.

## Pull Request Guidelines

1. Keep changes focused and explain the motivation in the PR description.
2. Add or update tests (`tests/`) and, for a workload change, its contract in `docs/WORKLOADS.md`.
3. Ensure the offline tests and the lint checks above pass.
4. For performance claims, include the run folder or workflow run and follow
   `REPRODUCIBILITY.md` (same measured identity; at least three independent runs before any
   regression claim). Do not present a comparison with another database engine as a goal.
5. Update `CHANGELOG.md` for user-visible changes.
6. Apply identical review criteria to every author and coding tool.
   Required GitHub CI is authoritative; local checks are recommended,
   and Oracle/Copilot/`agent-review` are optional advisory feedback.
   The responsible maintainer verifies final results and decides on merge.
   For `.github/workflows/bench.yml` and `scripts/file_regression_issue.py`,
   require explicit independent security/write-permissions assessment.

## Temporary code and tooling

Some changes are meant to exist only for a while: a one-time data migration, a debug helper, a
script that re-plots one experiment, or a workflow that repairs a single bad release. They are
fine when a permanent change would be heavier than the job. They must not quietly become
permanent maintenance work.

**When it is justified:** the job happens once or for a bounded period, and a manual command
or a script outside CI does it. Prefer a command in the PR description or a script under the
experiment's own folder to a new workflow, scheduled job or large test suite. Add a workflow or
tests for one-off code only when a mistake would corrupt committed results or published output.

**What the PR must state** (in the description, or in a comment at the top of the file):

- the purpose, in one sentence;
- the owner who removes it;
- the local issue that tracks its removal;
- the removal condition, and a review trigger such as a date or a release.

**Review checklist** for a temporary addition:

- [ ] The four items above are stated, and the removal issue exists.
- [ ] Nothing permanent (the Makefile, `bench.yml`, `scripts/compare_runs.py`,
      `scripts/run_provenance.py`, `scripts/regression_evidence.py`) starts depending on it.
- [ ] Its output is labelled either as a reproducible diagnostic or as a published baseline. A
      published result still needs a run folder and the rules in `REPRODUCIBILITY.md`.
- [ ] No scheduled job, required check or new dependency is added only for it.

**What this does not cover:** the comparison, provenance and regression-evidence code, the
pinned lane tooling, compatibility paths such as the archival pycubrid 1.0.0 lane, reproducible
tests and diagnostic utilities that are documented in `RUNBOOK.md`. These are permanent and are
changed through normal PRs.

**Example:** a script that re-plots the 2026-03-27 row-count sweep for one report goes in
`experiments/row-count-sweep/`, names its owner and a removal issue at the top, reads the raw
files in that run folder without changing them, and is deleted when the report is published. It
does not get a Makefile target or a CI job.

## Reporting Issues

When filing an issue, include:

- Workload and file affected (for example `python/bench_pycubrid.py::select_by_pk`)
- CUBRID server version and image digest
- pycubrid / sqlalchemy-cubrid versions (or source commit) and Python version
- The run folder or workflow run with raw results
- What you expected and what you measured

## Working with issues and coding agents

An observed slow run is **not automatically a regression**. Before filing a
correctness or performance issue, check the current code, overlapping open
issues and PRs, and the actual run artifacts. Distinguish hypotheses from
reproduced defects; a regression verdict requires comparable
`comparison_identity` values and at least three independent trials per side
as specified in `REPRODUCIBILITY.md`. Do not treat one timed sample, an
AI summary, or the advisory report job as a required CI throughput gate.

New issues start as `status: needs triage`. Maintainers verify type, scope,
duplicates and urgency against this repository's open queue before finalizing
one `priority: critical/high/medium/low` and one `size: XS/S/M/L/XL`.
The status is removed only after reviewing the persisted GitHub labels. Priority
means urgency, size means estimated effort; neither implies PR approval.

Human contributors may work on unclaimed tasks without an AI tool or a mandatory
pre-approval. Maintainer-operated autonomous agents must have authorization and
a confirmed implementer assignment before taking non-newcomer tasks. Coordinate
with active PR owners, keep one independent change per PR, and report which
tests, benchmark lanes and actual runs were **not** performed. Required final-head
GitHub CI and maintainer review remain authoritative. Historical plans in
`AGENTS.md` are context, not new fixed deadlines for everyday development.


## Issue difficulty (separate from size)

Alongside the existing priority and size review, maintainers and authorized
triagers apply **one difficulty label only when the evidence supports it**:

- `difficulty: beginner`: basic repository skills and clear, bounded checks.
- `difficulty: intermediate`: project-specific implementation or focused
  integration and failure-case validation.
- `difficulty: advanced`: specialist protocol, concurrency, data integrity,
  security, compatibility or architecture knowledge and correctness risk.

Consult the affected current default-branch source, issue evidence, acceptance
criteria, dependencies and overlapping PRs; do not infer difficulty from size,
priority, the title or keywords. If evidence is insufficient, leave difficulty
unset and record why. Re-fetch the saved labels and verify the difficulty or
the recorded reason it remains unset; remove the intake label only after
overall triage is complete. Do not change unrelated labels, priority, size,
ownership or triage status solely to classify difficulty.

Autonomous agents must never relabel existing newcomer-reserved issues; only
human maintainers may classify them without changing the reservation. Difficulty
does not authorize implementation, workflow execution, merging or release.
See the [shared difficulty rubric](https://github.com/cubrid-lab/.github/blob/main/docs/ISSUE_DIFFICULTY.md)
for examples. Existing repository-specific review and validation rules remain
unchanged.

## Issue handoff and development progress

Use the issue and PR's actual state as evidence. Classification, authorization,
implementation, review and completion are **different decisions**:

1. **Intake / triage:** A newly filed issue starts with `status: needs triage`.
   Check evidence or reproduction, duplicate open/closed issues and overlapping
   PRs, repository scope, type, priority, size, dependencies, and verifiable
   acceptance criteria. A maintainer removes the intake label only after
   confirming the saved GitHub metadata. Do not infer priority, size, difficulty, or triage
   completion automatically from the title or an AI suggestion.
2. **Ready:** Triage completion alone does not authorize development. Record
   the Ready decision in the issue only when the intended outcome and non-goals are bounded, blockers
   have been resolved, and any repository-specific product, architecture,
   safety or compatibility decisions have been accepted. Unresolved research
   remains investigation; blocked work records its dependency and next action.
3. **In Progress:** Before maintainer-directed or autonomous implementation,
   identify the actual implementer in the GitHub Assignee field, check whether
   another open PR already owns the change, and link the implementation PR to
   its issue. Human-led outside contributors may propose a change on an
   unclaimed issue without prior assignment or an AI-tool-specific approval;
   coordinate with existing assignees and follow the local contribution rules.
4. **In Review:** A PR is in review only when its scoped change and verification
   evidence are available. Check the required CI on the final PR head, test
   coverage appropriate to the risk, unresolved review findings and any
   repository-specific independent review or live-system validation. A bot
   review or passing CI cannot replace an outstanding product/safety decision.
5. **Done:** Record the actual disposition: a merged and validated change,
   a completed investigation with evidence, or an explained duplicate/not-
   planned closure. Use an issue-closing PR keyword only if merging actually
   satisfies its acceptance criteria. A merged PR is not proof that any
   deferred integration, fault, security or release verification has passed.

**Tracking without boards:** GitHub Issues and pull requests are the only
workflow tracker. The sole lifecycle label is `status: needs triage` for
unreviewed intake. Once triage is completed, remove that label after checking
the actual saved issue metadata; do not create `status: ready`, `status: in
progress`, or other duplicate workflow labels. Record the **Ready** decision,
remaining dependencies, and next action in the issue. For **In Progress**,
identify the actual implementer using Assignees and add a concise start/handoff
comment; link the working PR when it exists. **In Review** is visible from the
linked open, non-draft PR and its actual review/check status. A **Blocked**
issue records the blocker, responsible party, and unblock condition in a
comment. **Done** is the issue's Closed state with the recorded validated
outcome or explained disposition, not merely the existence of a merged PR.
Do not configure or depend on GitHub Projects/boards. Priority measures impact,
size estimates effort, and difficulty describes required expertise and correctness risk; none represents work-in-progress.
This guidance introduces no new automated merge gate and does not supersede
this repository's design, testing, security, or release requirements.

## Human-led and bounded autonomous contributions

Human-only and human-directed AI-assisted contributions are equally welcome under the existing unclaimed-work path; no agent tool or tool-specific reviewer is required.

`good first issue` and any newcomer-reserved task are exclusively for human-led contributors, including people who direct AI assistance. Autonomous agents (external or maintainer-operated) must never claim, comment on, edit, assign, relabel, close, implement, submit PRs for, or otherwise take over or bypass existing newcomer-reserved issues. There are no exceptions, even with specific maintainer authorization. Human maintainers manage any newcomer issue lifecycle; agents may discover and report new opportunities without taking ownership or touching existing newcomer-reserved issues.

External or maintainer-operated autonomous agents may participate only on explicitly authorized, narrowly scoped, non-reserved local issues with an accountable human operator and a verified GitHub assignee. Check ownership and overlapping PRs, record acceptance criteria, affected files, non-goals and stop conditions before work, and stop when scope, permission, safety or evidence is uncertain. This is not authorization for other work, workflow privileges, merge or release. Report material agent involvement, actual checks and results, omitted checks, residual risks and the extent of human verification truthfully. No evaluation score or author/self-review replaces applicable CI, independent review or required human approval; a separate agent review may satisfy an existing independent-review requirement only where local policy permits, never a required human approval.

Preserve reproducible benchmark methods, raw evidence, version/context, comparison semantics and actual run counts; no fabricated benchmark numbers. Existing local engineering, testing, security, review and release requirements remain unchanged. Record and review actual evidence from a bounded pilot before expanding autonomous participation.
