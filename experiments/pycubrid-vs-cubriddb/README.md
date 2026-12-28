# pycubrid vs CUBRIDdb, on demand

> **Status**: active
> **Question**: On one CUBRID server, how does one pinned pycubrid build compare with one pinned
> build of the official CUBRIDdb driver in equivalent workloads?
> **Tracking issue**: [#58](https://github.com/cubrid-lab/cubrid-benchmark/issues/58)

This comparison runs when somebody asks for it. No CI lane runs it, no gate reads it, and neither
driver has to win. It does not repeat the study in
[pycubrid-release-baseline](../pycubrid-release-baseline/README.md). It makes the same comparison
repeatable for any pycubrid build with one command.

## Methodology

- `scripts/official_driver_comparison.py` runs the existing harness,
  `scripts/driver_baseline_bench.py`, in one process per trial. The order of the drivers
  alternates between trials.
- Both drivers use one server, one host, one CPython version, the same rows and
  `autocommit=False` with a commit after each write.
- **Identity:** the run stops if a driver is not the requested one. For CUBRIDdb,
  `scripts/build_cubriddb.sh` records the source commit, the CCI commit, the compiler and the
  SHA-256 of the extension, and the run checks the installed extension against that record.
- **Release build:** the script builds CCI, the C library inside CUBRIDdb, with CCI's own release
  build script (CMake build type `RelWithDebInfo`). It records the build type and the compiler flags
  that it finds in the installed extension. The build, the run and the report refuse a record
  without them, another build type such as `Debug`, and code built without optimization.
- **Correctness:** each measured result is checked, outside the timed region except in the thread
  test: there the workers check each row while the clock runs, so the throughput includes the check.
- **No silent fallback:** if a driver, a trial or a case is missing or failed, the report says
  `not measured` with the reasons, has no numbers, and the command exits with status 1.
- **Reading a row:** the report shows the range of the trial medians for each driver. When the
  two ranges overlap, the run does not separate the drivers in that case.
- `executemany(prepared=True)` of pycubrid is a separate table, because it sends other requests
  than the default path.

## Run History

| Run ID | Date | Label | Comparable Group | Compares To | Key Finding |
|--------|------|-------|-----------------|-------------|-------------|
| [2026-12-28_pycubrid-1.18.0-cubrid-11.4](runs/2026-12-28_pycubrid-1.18.0-cubrid-11.4/README.md) | 2026-12-28 | pycubrid 1.18.0 vs a **debug build** of CUBRIDdb v11.3.0.51, CUBRID 11.4.7 | `fixed-cubrid11.4-official-driver-comparison-1-9c95b3cc06a1` | - | None. Not valid as a comparison with the release build of CUBRIDdb |

The run 2026-12-28_pycubrid-1.18.0-cubrid-11.4 measured a debug build of the official driver, by
mistake. Its CUBRIDdb numbers, and the ratios made from them, are not valid as a comparison with the
release build. [Its folder](runs/2026-12-28_pycubrid-1.18.0-cubrid-11.4/README.md) says how this
happened.

## Latest Conclusion

<!-- CONCLUSIONS: replace the next paragraph after the first run with a release build. -->
There is no conclusion yet. This page has one only after a run with a release build of CUBRIDdb.

### Limits

- The threads case measures Python threads in one process. Separate processes were not measured.
- Peak memory is not a like-for-like comparison: the pycubrid process also runs the fetch size and
  asyncio cases.
- Do not compare the numbers of a run with runs of another comparable group, such as
  `pycubrid-release-baseline`.

## Reproduction

```bash
# 1. The server. Use a disposable one: the harness creates and drops bench797_* tables.
docker run -d --name cubrid-bench-114 -e CUBRID_DB=testdb -p 127.0.0.1:33000:33000 cubrid/cubrid:11.4

# 2. The drivers, each in its own virtualenv with the same Python version.
scripts/build_cubriddb.sh v11.3.0.51 /tmp/cubriddb python3.12
python3.12 -m venv /tmp/pycubrid && /tmp/pycubrid/bin/pip install pycubrid==1.18.0

# 3. The comparison. Run it on an otherwise idle machine; five trials take about 20 minutes.
python scripts/official_driver_comparison.py run \
  --pycubrid-python /tmp/pycubrid/bin/python --pycubrid 1.18.0 \
  --cubriddb-python /tmp/cubriddb/venv/bin/python \
  --cubriddb-commit c63ab9c51353e5c80e02dd2c1a19d4640acb29f5 \
  --cubrid-container cubrid-bench-114 --prepared-batch --trials 5 \
  --shared-host cloud-vm \
  --out-dir experiments/pycubrid-vs-cubriddb/runs/2027-01-15_pycubrid-1.18.0-cubrid-11.4
```

Replace the date and the label in `--out-dir`; an existing folder is refused.

`--pycubrid` also takes a 40-character commit of a pycubrid that was installed from Git.
`python scripts/official_driver_comparison.py report <run-dir>` builds the report again from the
raw files.

Use `--shared-host <kind>` on a shared or temporary machine. The run is then not comparable with any
other run, because nothing shows that two runs had the same machine. Use `--fixed-host <name>` only
for a dedicated benchmark machine. With neither, the run records the host's name.

A new run records its own command, without the password, and the host's name and memory in
`run.yaml`. The first measured run of a comparable group is the baseline, and later ones are
recorded as candidates of it.
