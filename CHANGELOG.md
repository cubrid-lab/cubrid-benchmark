# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Removed
- Every path that could start, install or contact MySQL (#80): the `mysql:8.0` service in the full
  workflow run and `docker/compose.yml`, the PyMySQL, `mysql2` and `go-sql-driver/mysql`
  dependencies, the MySQL benchmark modules, schema and scenarios, `make historical-python-mysql`,
  `apply_schema.py --with-mysql`, and the `canonical_*` schemas with `seed_canonical.py`, whose tables
  no benchmark or scenario reads. Recorded results are unchanged, and
  `REPRODUCIBILITY.md` names a revision that has the code and shows how to remove an old MySQL
  container.

### Fixed
- The ORM overhead workers (`worker_raw_pycubrid.py`, `worker_sqlalchemy_core.py`,
  `worker_sqlalchemy_orm.py`) now compute each operation's `throughput_ops_s` from that
  operation's own measured window, not from the duration of the whole run. Recorded runs are
  unchanged, and new runs are not comparable in throughput with runs recorded before this fix
  (#152).

### Changed
- Results from the full workflow run now name `pycubrid` or `sqlalchemy-cubrid` and `cubrid` instead
  of `mixed`. `emit_benchforge_v2.py` refuses `--database cubrid` when a benchmark in the file names
  another database. `generate_report.py` shows no change for a row whose baseline has another driver
  or database, such as an older `mixed` row.
- `make tier0-go` runs its smoke test. The old filter, `TestTier0`, matched no test, so the target
  passed without connecting.
- `tests/test_cubrid_only_lanes.py` scans the files that a lane can run and fails on the drivers,
  images, URLs and settings of other databases that it lists. The pull request checks now also run
  for changes to `docker/`, `go/`, `rust/`, `scenarios/`, `schema/` and `typescript/`.
- Use the current organization name everywhere: "CUBRID Lab" in prose and the license, and
  `cubrid-lab` in URLs (repository links, the Rust `cubrid-rs` git dependency at the same pinned
  rev, and the `benchforge_v2.json` schema `$id`). The Go benchmark module path is now
  `github.com/cubrid-lab/cubrid-benchmark/go`. The Go benchmarks now require
  `github.com/cubrid-lab/cubrid-go v0.3.0` (previously `github.com/cubrid-labs/cubrid-go v0.2.1`)
  and import the driver under the new path. The benchmark code only uses `db.Begin()` (no `BeginTx`
  options; v0.3.0 only changes the error prefix for rejected options) and passes plain ASCII
  strings and integers as `?` arguments, with no backslashes, NUL/Ctrl-Z or NaN/Inf, so the v0.3.0
  parameter escaping and validation changes do not affect it. v0.3.0 adds an extra `CHECK_CAS`
  round trip after autocommitted statements, so Go results from v0.3.0 and v0.2.1 may not be
  directly comparable.

### Documentation
- Add the CUBRID Lab brand icon to the README.
- Agent PR review route (maintainer decision, 2026-10-15): `AGENTS.md` and `CONTRIBUTING.md`
  now say that a standalone agent's PR needs a substantive submitted Copilot review or a review
  by a maintainer other than its author, recorded on the PR. Reviews by other people or by other
  AI agents do not satisfy the route, and AI review is limited to two published rounds per PR.
  Under every route, changes to `.github/workflows/bench.yml` and `scripts/file_regression_issue.py`,
  which write to GitHub, need a review that explicitly assesses them, confirmed by a maintainer.
- Current-facing docs describe the maintained scope: a same-server regression laboratory for
  pycubrid and sqlalchemy-cubrid with CUBRIDdb as a reference, not a cross-database race.
  - `README.md` lists current experiments with their actual statuses and runs, and a separate
    historical cross-database table with dates, pinned versions, run folders and limitations. It
    also has a copyable CUBRID-only quick start and explains trials vs rounds and the metric
    labels.
  - `AGENTS.md`, `CONTRIBUTING.md`, `docs/METHODOLOGY.md` and `REPRODUCIBILITY.md` drop vanished
    commands, mark the "4.5–6× slower than MySQL" target and the `pycubrid / PyMySQL` ratio as
    historical, correct that PyMySQL is pure Python, and separate the current lanes from the
    historical compose environment.
  - `BENCHMARK_PLAN.md`, `PRD.md` and `ROADMAP.md` carry historical-status banners. Links and
    the draft-issue target default (`TARGET_REPO`, `gap_to_issue.py`) use the `cubrid-lab`
    organization.
  - `tests/test_docs.py` checks links, documented `make` targets, organization URLs and the
    historical framing.
- `experiments/pycubrid-release-baseline/README.md` has a correction: its records point to a CUBRIDdb
  built with an unoptimized `Debug` CCI, so its CUBRIDdb numbers and the pycubrid / CUBRIDdb ratios
  are not a comparison with a release build. The run folder is unchanged.

### Changed
- The maintained Python workloads have explicit scenario contracts (`SCENARIOS` in each module,
  listed in `docs/WORKLOADS.md`, checked by `tests/test_workload_contracts.py`).
  - **Extended workloads (`tier1-extended-v2`).** `prepared_statement` is now
    `execute_parameterized_loop`: it was an ordinary `execute` loop, not prepared-statement
    reuse. `batch_insert` is now `executemany_literal_batch` (FC20), and there is a new opt-in
    `executemany_prepared_batch` (`executemany(prepared=True)`, FC2 + FC21, with
    `BENCH_EXECUTEMANY_PREPARED=1`). `connect_disconnect` is now `connect_query_close` and
    `concurrent_select` is now `concurrent_select_4_threads`. Seeding is untimed, every row
    is verified, and an untimed packet probe proves each claimed protocol path and records the
    counts in `extra_info`.
  - **SQLAlchemy Tier 2 (`tier2-sqlalchemy-v2`).** Clearing is untimed, results are verified,
    and a statement probe records the SQL each scenario issued. On the current dialect, ORM
    bulk inserts send one INSERT per row. The scenarios are renamed to say what they compare,
    and they are not equivalent pairs.
  - Results under the old names are a historical series.
- Regression reports now go through one evidence decision, `scripts/regression_evidence.py`.
  Every run directory is one independent trial, and repeated runs or copies are excluded. The
  decision is one of `error`, `not_comparable` (including unpinned or dirty source and mixed
  software), `insufficient_evidence` (fewer than 3 trials a side), `equivalent`, `investigate`
  or `reproduced_regression`. A reproduced regression is a median decline of at least 10% with
  every candidate trial below every baseline trial. `nightly_compare.py` reports the decision
  (`evidence=`) and sets `open_issue` only for a reproduced regression, so a single run never
  qualifies. `make gap-issues` and `gap_to_issue.py` draft only from an eligible evidence
  report and no longer accept a compare report that merely claims replications. The new
  `scripts/file_regression_issue.py` plans by default, files only into this repository with
  dedup by key, and treats a `gh` failure as an error. No workflow calls it.
- The workflow measures pinned current releases instead of only pycubrid 1.0.0.
  `python/constraints-current.txt` pins pycubrid 1.12.0, sqlalchemy-cubrid 1.11.0, SQLAlchemy
  2.1.4 and pytest-benchmark 5.3.0, and `python/lanes.json` defines the cells:
  `representative` (weekly and manual, Python 3.12 × CUBRID 11.4), `release` (manual, Python 3.11
  and 3.14 × CUBRID 10.2 and 11.4) and `archival` (manual, the legacy pycubrid 1.0.0 matrix,
  labelled as not current support evidence). The old `matrix` lane is replaced by `archival`.
- Each cell checks its installed versions before measuring (`scripts/python_lanes.py
  verify-install`): exact pins, index installs, `pycubrid.__version__` and the dialect's
  SQLAlchemy range. An optional `pycubrid_source_sha` input measures a pycubrid commit, and its
  `direct_url.json` commit is checked. Each cell writes `versions.json` and `cell.json`.
  `scripts/generate_manifest.py --glob/--expect-cell` builds the manifest and fails when a
  planned cell is missing.
- The maintained Python track is CUBRID-only. `make tier0`, `tier1-python`,
  `tier1-python-extended`, `tier2-python`, `bench-verify` (and so `make all`) run only the pycubrid
  and sqlalchemy-cubrid modules. `make seed` seeds CUBRID only (`apply_schema.py --with-mysql`
  also seeds MySQL). `python/conftest.py` no longer opens a MySQL connection or creates MySQL
  tables for every session; `mysql_conn` is created only when a historical module requests it.
  PyMySQL left `python/requirements.txt`. The historical PyMySQL sources stay at their paths and
  run only through the opt-in `make historical-python-mysql`, after a separate
  `pip install -r python/requirements-historical-mysql.txt`. That target runs the archived modules
  at the current revision; it is not a protocol-accurate reproduction of the archived
  experiments. The CUBRID-only workflow lanes now use the
  repository conftest. Historical cross-database experiments are unchanged. This is a scope
  decision, not a claim about MySQL or PyMySQL performance.

### Fixed
- Reject duplicate JSON keys in result files passed to `scripts/compare_runs.py` (#149).
- `scripts/generate_manifest.py` now rejects two result files with the same `cell_id` also when
  no `--expect-cell` is given: it exits 1, names the repeated IDs and writes no manifest.
  Results without a `cell_id` still work (#139).
- `scripts/normalize_results.py` now exits 2 with a short error and no output when the input
  is not valid JSON, is not UTF-8, or its top level is not an object, from a file or from
  stdin. It used to print a traceback and exit 1 (#136).
- `scripts/collect_metrics.py` now rejects a benchmark result that contains a non-finite number
  (a nested `NaN`, `Infinity`, `-Infinity` or an overflowing exponent such as `1e999`) with exit
  status 2 and `result_status` `invalid_json` when the child exits 0, instead of treating it as
  valid JSON. A child failure still returns its own exit code, finite results are unchanged, and
  the metrics artifact is written as strict JSON with no non-finite numbers (#94).
- Pin `pytest==9.1.1` in `python/constraints-current.txt` and
  `python/constraints-archival-1.0.0.txt`. The pinned lanes installed the newest pytest next to
  `pytest-benchmark==5.3.0`, and pytest 9.2.0 removed the private `Function._nodeid` that
  pytest-benchmark 5.3.0 reads, so every scheduled run since 2026-11-08 failed while collecting
  `python/bench_pycubrid.py`. pytest-benchmark stays at 5.3.0, so the measured comparison identity
  (which records pytest-benchmark, not pytest) is unchanged (#79).
- `scripts/compare_runs.py` now rejects a non-finite `--alert-threshold` or `--fail-threshold`
  (`nan`, `inf`, `-inf`) with exit 2 before it reads either run. NaN passed the existing
  non-negative and ordering checks and classified every slowdown as neutral, and an infinite
  threshold was written to the report as non-standard JSON (#96).
- `scripts/pr_comment.py` no longer renders a passing verdict from an incomplete comparison
  report. A missing summary or `overall_status`, an unrecognized status, a comparable report with
  no operations, a `total_operations` that does not match the listed operations, or an operation
  without a name, a known status or finite numbers now exits 1 with a diagnostic and prints
  nothing. A `not_comparable` report with no operations still renders its reasons (#97).
- `scripts/compare_runs.py` now treats a zero or negative baseline or candidate throughput as
  invalid input (exit 2) instead of giving it a pass, alert or fail verdict, in every result format
  (normalized list, custom `results`, pytest-benchmark). A change that is not a finite number is
  rejected instead of being written to the report as `Infinity` (#99).
- `scripts/normalize_results.py` now fails with `InvalidBenchmarkStats` (exit 2, no output) when
  any benchmark entry is not an object, has no name, or has no `stats` object, naming the entry
  index. It used to skip such an entry and report the remaining workloads as a complete,
  successful conversion (#90).
- `scripts/generate_manifest.py` now rejects a packaged cell whose declared `result_file` is an
  absolute path or resolves outside the cell directory (for example `../other-cell/result.json` or
  a symlink to another cell's file), naming the cell file and the declared path. Such a path used
  to record another cell's measurement as this cell's (#93).
- The three-independent-trial rule can no longer be lowered. `scripts/regression_evidence.py`
  rejects `--min-trials` (and `evaluate(min_trials=...)`) below 3, and `scripts/gap_to_issue.py`
  rejects `--min-replications` below 3, so one or two trials per side can no longer be classified
  as a reproduced regression that is eligible for an issue. Higher minimums still work (#98).
- `scripts/run_provenance.py capture` no longer records an unverified checkout as clean. A
  `git status` that fails, times out or cannot run is recorded as `benchmark_source_dirty:
  unknown` (which regression evidence rejects) instead of `false`. `benchmark_source_sha` is now
  the checked-out `HEAD` rather than `GITHUB_SHA`, and the event SHA is recorded separately as
  `benchmark_event_sha`. Existing run folders are unchanged (#103).
- `scripts/compare_runs.py` now rejects a result file with a malformed entry (exit 2, file and
  entry named) instead of skipping it, in all three formats: a normalized entry that is not an
  object or lacks a name or numeric value, a custom `results` entry without `ops_per_sec` or
  `scans_per_sec`, and a pytest-benchmark entry without a name, `stats` object or throughput.
  When both runs had the same malformed entry, the skipped entries left matching operation sets
  and a verdict on incomplete evidence. A malformed `results` object no longer falls back to the
  `benchmarks` list. Every committed `results.json` still loads (#105).
- `scripts/wait_for_cubrid.py` now rejects a `--timeout` or `--interval` that is not a finite
  number of seconds greater than zero (exit 2), instead of looping forever on an infinite
  timeout or raising from `time.sleep` on a negative interval. A retry sleep is capped by the
  time left before the deadline, and no new connection attempt starts after it.
- The required-result gate (`scripts/check_required_results.py`) now requires a nonempty
  `benchmarks` list in a pytest-benchmark result. A string or object under `benchmarks`, a
  top-level JSON list, invalid JSON and invalid UTF-8 now fail the gate with a diagnostic that
  names the file, instead of passing or raising an uncaught exception.
- `scripts/collect_metrics.py` now exits 2 before removing any file or starting the command
  when `--metrics-json` names the same file as `--result-json` (also through a relative/absolute
  alias or a link). Previously the metrics wrapper replaced the raw benchmark result and the
  wrapper reported success. Paths that link to each other in a loop are refused too, and a
  stale result that only links to itself is still removed before the command runs.
- `run.yaml` files with a key repeated in the same mapping (for example two `arm`,
  `comparable_group` or `comparison_identity` keys, or two `comparison_identity.python` fields)
  are now rejected with the file, key path and line numbers instead of silently keeping the last
  value; `compare_runs.py` exits with the error code. The same key in different mappings or list
  items is still accepted, and the text lines of a `>` or `|` block such as `notes:` are no longer
  read as keys. Every committed `run.yaml` still parses to the same metadata, apart from those
  stray note lines.
- An explicit `arm: null` (or empty `arm`) in `run.yaml` is now rejected as not comparable, and
  such a run is never selected as a baseline. Only a run without an `arm` key falls back to its
  `role` (`compare_runs.run_arm()`). Every stored run resolves to the same arm as before.
- Repeated runs of the baseline condition now count as baseline trials. A run records its
  comparison `arm` (`baseline` or `candidate`) next to its lifecycle `role`. A repeat of the
  baseline condition is `role: candidate`, `arm: baseline` (`run_provenance.py capture --arm
  baseline`), so one baseline run plus two repeats are three baseline trials for
  `regression_evidence.py`. `compare_runs.py`, `select_baselines()`, `regression_evidence.py` and
  `nightly_compare.py` check the arm. A candidate-arm run on the baseline side, a baseline-arm run
  on the candidate side, and a `role: baseline` run that claims the candidate arm are rejected as
  not comparable. Stored runs without `arm` keep their `role` as their arm, and the candidate is
  never selected as its own baseline.
- The pinned Python lanes are more self-contained and better labelled:
  - The `archival` lane rejects the `pycubrid_source_sha` dispatch input in the `plan` job, before
    any cell installs, because its cells and manifest name the pycubrid 1.0.0 reproduction.
  - `python/constraints-archival-1.0.0.txt` pins `pytest-benchmark==5.3.0`, which
    `verify-install` checks like every pin.
  - `run_provenance.py capture --versions-file` copies the verified file to the run's
    `raw/versions.json`, so `verified_versions_file: raw/versions.json` no longer points outside
    the run folder.
  - `experiments/pycubrid-pinned-lane-demo` ships `run.sh`, and its `experiment.yaml` lists the
    complete commands for each recorded run.
- `scripts/normalize_results.py` and `scripts/emit_benchforge_v2.py` no longer write
  `"range": "+/- inf%"` when finite but extreme `stddev` and `mean` values overflow their ratio.
  Both converters format the range with the shared `benchmark_stats.range_percent()`, which
  raises `InvalidBenchmarkStats` for a non-finite ratio. `normalize_results.py` then exits 2 and
  `emit_benchforge_v2.py` exits 1, as for other invalid statistics.
- The manual full suite (`lane=full`) no longer fails because an optional track's benchforge v2
  conversion fails. Normalizing and converting the required Python Tier 1 result stays required.
  The Python Tier 1 Extended and Tier 2 conversions are separate optional steps that run only
  after their track succeeded, and their outcomes are reported with the other optional tracks.
- `scripts/collect_metrics.py` no longer reports a misleading peak-RSS delta. It records
  `child_peak_rss_kb`, the measured child's own peak RSS, only when the wrapper had no earlier
  child. Otherwise the value is `null` with a reason and a warning. It also converts macOS bytes
  to KiB, marks unknown platform units as unavailable, records `result_status`, removes a stale result file before
  the command starts, and exits 2 when a successful command leaves a missing or invalid (including
  non-UTF-8) result file instead of crashing.
  `peak_rss_delta_kb` and the `_kb` before/after fields remain as deprecated compatibility fields.
- `scripts/normalize_results.py` and `scripts/emit_benchforge_v2.py` no longer write
  `mean + z * stddev` normal-model estimates as `p95_latency` / `p99_latency`. Those keys now hold
  observed percentiles of pytest-benchmark's per-round samples (`stats.data`, seconds per call
  within a round; Hyndman-Fan type 7), only with at least 20 (p95) or 100 (p99) samples. Each
  result records
  `latency_samples`, `latency_sample_source` and `latency_quantile_method`, or
  `latency_percentiles_unavailable` (Python Tier 1 has 5 rounds, so it reports unavailable).
  Non-finite or non-positive means and throughput, negative stddev and invalid samples now fail
  the conversion (`normalize_results.py` exits `2`). Compatibility: consumers must treat a missing
  `p95_latency` / `p99_latency` as unavailable. Historical values under these names were
  estimates and stay unchanged in their run folders.
- The benchmark workflow runs on a bounded schedule again. The daily cross-language nightly and
  the weekly matrix are replaced by one weekly CUBRID-only `representative` lane (CUBRID 11.4:
  Tier 0, pycubrid Tier 1, provenance, report-only comparison). The cross-language suite
  (`lane=full`) and the matrix (`lane=matrix`) now run only through manual dispatch. Pull
  requests and pushes that touch benchmark code run offline tests, workflow policy checks and a
  CUBRID-only correctness smoke; docs-only changes run nothing.
- Every job has a timeout, every action is pinned to a commit SHA, and the token is read-only
  except for the manual full suite's gh-pages publish. No lane opens regression issues.
- Uploads keep whatever was produced (`if-no-files-found: warn`) instead of adding "no files
  found" failures after the first error. `scripts/check_required_results.py` fails a lane whose
  required measurement is missing. Optional full-suite tracks are reported instead of stopping
  the run. `inject_failure` checks this behaviour on demand. The scheduler state
  (`disabled_inactivity` since 2026-06-22) is recorded in `RUNBOOK.md`.
- `scripts/generate_sweep_charts.py` draws into the folder of the run it reads. It always wrote into
  the 2026-03-27 run, so charting another run replaced that run's committed figure. The title now
  gives the version and iteration count of the run instead of those of the 2026-03-27 run.
- `scripts/aggregate_native_ping_hotpath.py` regenerates the committed 2026-04-22 report exactly.

### Removed
- `scripts/generate_run_yaml.py` (#74). It wrote a `run.yaml` without a `comparison_identity`, so the
  comparison tools could not use the run. Record a run with `scripts/run_provenance.py capture`.

### Added
- On-demand comparison of pycubrid with the official CUBRIDdb driver.
  `scripts/build_cubriddb.sh` builds CUBRIDdb from a pinned commit, and
  `scripts/official_driver_comparison.py` checks the identity of both drivers, measures them in
  alternating order and writes an immutable run folder. A missing or wrong driver, trial or case
  ends as `not measured` with exit status 1, and so does a CUBRIDdb that is not an optimized release
  build. The run of 2026-12-28 in `experiments/pycubrid-vs-cubriddb/` measured a debug build of
  CUBRIDdb by mistake and is marked as not valid (#58).
- `requirements-dev.txt` for the offline tests (PyYAML, jsonschema format checks),
  `scripts/wait_for_cubrid.py` and `tests/test_workflow_policy.py`.
- The nightly comparison no longer copies the historical baseline's `comparable_group` into its
  candidate. `scripts/run_provenance.py capture` measures the candidate's own identity: runner
  image, CPU, OS/kernel, Docker, CUBRID image digest and build, Python and the workload
  definition. Driver and source versions are recorded separately as `software_under_test`, and
  `comparable_group` is derived from the identity. `scripts/compare_runs.py` now reports
  `not_comparable` (exit code `3`, no verdict) for missing, blank, copied or edited groups,
  different identities, wrong roles, and operation or unit mismatches. It also rejects result
  files that repeat a benchmark name. The nightly workflow selects only an identical-identity
  baseline (`scripts/nightly_compare.py`), reports `not comparable / needs fresh baseline`
  otherwise, and opens a regression issue only for a comparable regression. `make compare` keeps
  historical pairs usable with the explicit `--allow-legacy-group-match` flag.
- Python Tier 1 (`python/bench_pycubrid.py`) now measures actual CRUD rows. The table uses
  explicit primary keys `1..10000` instead of `AUTO_INCREMENT`, every round (warm-up included)
  starts from a verified seeded state built outside the timed region, and every SELECT row,
  UPDATE/DELETE affected-row count and final table state is checked; a miss fails the run.
  Before this fix every measured SELECT-by-PK/UPDATE/DELETE round after the warm-up addressed
  keys that no longer existed. Tier 1 results recorded before this change are a different
  workload and must not be compared with the corrected series
  (`experiments/tier1-python-workload`). Requires `pytest-benchmark>=5.0` (pedantic `teardown`).

## [0.1.0] - 2026-03-17

### Added
- Initial project scaffolding
- Multi-language benchmark suite for CUBRID database
- Python, TypeScript, and Go benchmark implementations
- Docker setup for test environment
- Schema and test data management
- Benchmark result collection and reporting
