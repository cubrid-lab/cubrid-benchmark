#!/usr/bin/env bash
# Build the official CUBRIDdb driver from a pinned tag or commit into its own virtualenv.
#
# Usage: scripts/build_cubriddb.sh <git-ref> <work-dir> [python]
#
# Creates <work-dir>/venv and writes <work-dir>/venv/cubriddb-build.json: the driver commit, the
# CCI commit, the compiler and the SHA-256 of the installed extension module.
# scripts/official_driver_comparison.py refuses a CUBRIDdb that does not match this record, because
# the version in the package metadata does not identify the source.
#
# Needs git, cmake, make, a C/C++ compiler, OpenSSL headers and the Python headers.
set -euo pipefail

REF=${1:?git ref of cubrid-python, for example v11.3.0.51}
WORK=${2:?new work directory}
PYTHON=${3:-python3.12}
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

mkdir -p "$WORK/src/cci-src/build_x86_64_release"
(cd "$WORK/src/cci-src/build_x86_64_release" && cmake .. && make -j"$(nproc)") > "$WORK/cci-build.log" 2>&1 \
  || { tail -20 "$WORK/cci-build.log" >&2; exit 1; }
# setup.py calls build_cci.sh, which would build CCI again; the library is already there.
printf '#!/bin/bash\nexit 0\n' > "$WORK/src/build_cci.sh"

"$PYTHON" -m venv "$WORK/venv"
"$WORK/venv/bin/python" -m pip install -q setuptools "$WORK/src"

"$WORK/venv/bin/python" -I - "$WORK/venv/cubriddb-build.json" "$REPO" "$REF" "$COMMIT" "$CCI_COMMIT" \
  "$(cc --version | head -1)" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

import _cubrid

out, repository, ref, commit, cci_commit, compiler = sys.argv[1:]
record = {
    "repository": repository,
    "ref": ref,
    "commit": commit,
    "cci_commit": cci_commit,
    "compiler": compiler,
    "extension_sha256": hashlib.sha256(Path(_cubrid.__file__).read_bytes()).hexdigest(),
}
Path(out).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
PY
echo "CUBRIDdb python: $WORK/venv/bin/python"
