# This run measured a debug build of CUBRIDdb

**Do not use the CUBRIDdb numbers of this run, or any ratio made from them, as a comparison of
pycubrid with the release build of CUBRIDdb.**

`scripts/build_cubriddb.sh` built CCI, the C library inside CUBRIDdb, without a CMake build type.
CCI then chooses `Debug`. The debug information of the measured extension (SHA-256 `3e393605...` in
`raw/drivers.json`) shows that the CCI sources were compiled with `-g -fno-inline` and without
optimization. The official build script uses `RelWithDebInfo`, which has `-O2`. How much this
changed the times was not measured.

- `raw/` is unchanged, so the record of what was measured stays complete.
- `derived/` was made again with the corrected tool, which refuses a build without a recorded build
  type. It says `not measured` and has no numbers.
- `run.yaml` has a changed `notes` line. Its `host_class` and `comparable_group` say `fixed`, but the
  machine was a shared cloud virtual machine, not a fixed benchmark machine.
