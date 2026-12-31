#!/usr/bin/env bash
# Build the official CUBRIDdb driver from a pinned tag or commit into its own virtualenv.
#
# Usage: scripts/build_cubriddb.sh <git-ref> <work-dir> [python]
#
# Creates <work-dir>/venv and writes <work-dir>/venv/cubriddb-build.json: the driver commit, the
# CCI commit, the compiler, the CMake build type of CCI, the compiler flags found in the installed
# extension module and its SHA-256.
# scripts/official_driver_comparison.py refuses a CUBRIDdb that does not match this record, because
# the version in the package metadata does not identify the source.
#
# Needs git, cmake, make, GCC, binutils, OpenSSL and ncurses headers and the Python headers.
set -euo pipefail

REF=${1:?git ref of cubrid-python, for example v11.3.0.51}
WORK=${2:?new work directory}
PYTHON=${3:-python3.12}
SCRIPTS=$(cd "$(dirname "$0")" && pwd)
REPO=https://github.com/CUBRID/cubrid-python.git

if [ -e "$WORK" ]; then
  echo "refusing to build into existing $WORK" >&2
  exit 1
fi
mkdir -p "$WORK"
WORK=$(cd "$WORK" && pwd)

git init -q "$WORK/src"
git -C "$WORK/src" fetch -q --depth 1 "$REPO" "$REF"
git -C "$WORK/src" checkout -q FETCH_HEAD
git -C "$WORK/src" submodule update -q --init --depth 1
COMMIT=$(git -C "$WORK/src" rev-parse HEAD)
CCI_COMMIT=$(git -C "$WORK/src/cci-src" rev-parse HEAD)

# This is what setup.py does for a release: build_cci.sh runs CCI's own build.sh, whose default mode
# "release" is the CMake build type RelWithDebInfo. Plain "cmake .." would be a Debug build without
# optimization. build_cci.sh calls "sh build.sh", but build.sh needs bash.
(cd "$WORK/src/cci-src" && MAKEFLAGS="-j$(nproc)" bash build.sh) > "$WORK/cci-build.log" 2>&1 \
  || { tail -20 "$WORK/cci-build.log" >&2; exit 1; }
# setup.py calls build_cci.sh, which would build CCI again; the library is already there.
printf '#!/bin/bash\nexit 0\n' > "$WORK/src/build_cci.sh"

"$PYTHON" -m venv "$WORK/venv"
"$WORK/venv/bin/python" -m pip install -q setuptools "$WORK/src"

# Fails if the installed extension was not built with optimization.
"$WORK/venv/bin/python" -I "$SCRIPTS/cubriddb_build_record.py" \
  --out "$WORK/venv/cubriddb-build.json" \
  --cmake-cache "$WORK/src/cci-src/build_x86_64_release/CMakeCache.txt" \
  --repository "$REPO" --ref "$REF" --commit "$COMMIT" --cci-commit "$CCI_COMMIT" \
  --compiler "$(cc --version | head -1)"
echo "CUBRIDdb python: $WORK/venv/bin/python"
