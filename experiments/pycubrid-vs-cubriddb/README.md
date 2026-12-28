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
- **Correctness:** each measured result is checked outside the timed region.
- **No silent fallback:** if a driver, a trial or a case is missing or failed, the report says
  `not measured` with the reasons, has no numbers, and the command exits with status 1.
- **Reading a row:** the report shows the range of the trial medians for each driver. When the
  two ranges overlap, the run does not separate the drivers in that case.
- `executemany(prepared=True)` of pycubrid is a separate table, because it sends other requests
  than the default path.

## Run History

| Run ID | Date | Label | Comparable Group | Compares To | Key Finding |
|--------|------|-------|-----------------|-------------|-------------|
| [2026-12-28_pycubrid-1.18.0-cubrid-11.4](runs/2026-12-28_pycubrid-1.18.0-cubrid-11.4/derived/comparison.md) | 2026-12-28 | pycubrid 1.18.0 vs CUBRIDdb v11.3.0.51, CUBRID 11.4.7 | `fixed-cubrid11.4-official-driver-comparison-1-9c95b3cc06a1` | - | CUBRIDdb is faster with one connection; pycubrid is faster with several threads and with prepared batches |

## Latest Conclusion

pycubrid 1.18.0 against CUBRIDdb v11.3.0.51 on CUBRID 11.4.7, five trials each, on a shared cloud
virtual machine. Ratios are pycubrid time divided by CUBRIDdb time.

- **One connection:** pycubrid took 1.23 to 1.41 times as long for connecting, single-row writes
  and reading 10,000 rows. The run does not separate the drivers for a SELECT by primary key.
- **Default `executemany()`:** pycubrid took 1.83 to 1.93 times as long.
- **Opt-in `executemany(prepared=True)`:** pycubrid took 0.49 to 0.59 times as long as
  `executemany()` of CUBRIDdb.
- **Threads:** with 8 and 32 threads, each with its own connection, pycubrid answered 3.4 and 3.7
  times as many queries per second. The throughput of CUBRIDdb did not rise with more threads.
  Its C extension never releases Python's global interpreter lock (no `Py_BEGIN_ALLOW_THREADS`
  in `cubrid_ext/` at the measured commit), so one thread that waits for the server blocks the
  others.

### Limits

- The host is a shared virtual machine with 4 CPUs, and the server ran on it too. The absolute
  times are not transferable. The 1-minute load average at the end of a trial was between 1.5 and
  8.0. That includes the trial itself; the load before a trial was not recorded.
- The threads case measures Python threads in one process. Separate processes were not measured.
- Peak memory is not a like-for-like comparison: the pycubrid process also runs the fetch size and
  asyncio cases.
- Do not compare these numbers with runs of another comparable group, such as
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
  --out-dir experiments/pycubrid-vs-cubriddb/runs/<date>_<label>
```

`--pycubrid` also takes a 40-character commit of a pycubrid that was installed from Git.
`python scripts/official_driver_comparison.py report <run-dir>` builds the report again from the
raw files.

Use `--shared-host <kind>` on a shared or temporary machine. The run is then not comparable with any
other run, because nothing shows that two runs had the same machine. Use `--fixed-host <name>` only
for a dedicated benchmark machine. With neither, the run records the host's name.

A new run records its own command, without the password, and the host's name and memory in
`run.yaml`. The first run, 2026-12-28, was made before that, so its exact command and memory size
are not known, and the commands above are an example. Its files show what they share: the same
driver versions and commits, five trials and the prepared batch. They also show what differs: its
virtualenvs were under `/tmp/cdb`, its host is recorded as `fixed:cloud-sandbox-vm`, and it
connected to `localhost`. The first measured run of a comparable group is the
baseline, and later ones are recorded as candidates of it.
