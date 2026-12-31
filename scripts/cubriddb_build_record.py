#!/usr/bin/env python3
"""Record how a CUBRIDdb was built, and refuse one that was not built like a release.

``build_cubriddb.sh`` runs this with the interpreter that has the new driver installed, so it uses
only the standard library. ``official_driver_comparison.py`` applies ``build_problems`` again to the
record it reads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

# What CCI's build.sh passes to CMake in its default mode, "release".
RELEASE_BUILD_TYPE = "RelWithDebInfo"


def cmake_build_type(cache: str) -> str | None:
    """The build type in the text of a CMakeCache.txt."""
    match = re.search(r"^CMAKE_BUILD_TYPE:\w+=(.+)$", cache, re.MULTILINE)
    return match[1] if match else None


def compiler_flags(debug_info: str) -> list[str]:
    """The different compilers and flags in the output of ``readelf --debug-dump=info``.

    GCC writes them into the debug information of each source file that it compiles.
    """
    producers = re.findall(r"DW_AT_producer\s*:\s*(?:\(.*?\): )?(.+)", debug_info)
    return sorted({producer.strip() for producer in producers})


def build_problems(build_type: Any, flags: Any) -> list[str]:
    """Why a CUBRIDdb with this build type and these compiler flags is not a release build."""
    problems = []
    if build_type != RELEASE_BUILD_TYPE:
        found = f"is {build_type}" if build_type else "was not recorded"
        problems.append(f"the CCI build type of CUBRIDdb {found}, expected {RELEASE_BUILD_TYPE}")
    if not isinstance(flags, list) or not flags:
        problems.append("the CUBRIDdb build does not record its compiler flags")
    else:
        for unit in flags:
            # The last -O flag of a command counts.
            if (re.findall(r"(?<!\S)-O\S*", str(unit)) or [""])[-1] not in ("-O2", "-O3"):
                problems.append(f"CUBRIDdb has code built without optimization: {unit}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--cmake-cache", required=True)
    for name in ("--repository", "--ref", "--commit", "--cci-commit", "--compiler"):
        parser.add_argument(name, required=True)
    args = parser.parse_args()

    import _cubrid

    extension = Path(_cubrid.__file__)
    dump = subprocess.run(
        ["readelf", "--debug-dump=info", "--dwarf-depth=1", str(extension)],
        capture_output=True,
        text=True,
        check=True,
    )
    record = {
        "repository": args.repository,
        "ref": args.ref,
        "commit": args.commit,
        "cci_commit": args.cci_commit,
        "compiler": args.compiler,
        "cci_build_type": cmake_build_type(Path(args.cmake_cache).read_text(encoding="utf-8")),
        "compiler_flags": compiler_flags(dump.stdout),
        "extension_sha256": hashlib.sha256(extension.read_bytes()).hexdigest(),
    }
    print(json.dumps(record, indent=2))
    problems = build_problems(record["cci_build_type"], record["compiler_flags"])
    if problems:
        raise SystemExit("\n".join(f"ERROR: {problem}" for problem in problems))
    Path(args.out).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
