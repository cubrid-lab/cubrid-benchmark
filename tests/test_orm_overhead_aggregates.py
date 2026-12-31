"""Committed ORM overhead summaries must be reproducible from their raw measurements."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any, cast

import pytest

_ = sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.mark.parametrize(
    "module_name",
    ["aggregate_multitrial", "aggregate_native_ping_hotpath"],
)
def test_aggregates_reproduce_committed_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module_name: str
) -> None:
    module = cast(Any, importlib.import_module(f"scripts.{module_name}"))
    committed_dir = cast(Path, module.DERIVED_DIR)
    monkeypatch.setattr(module, "DERIVED_DIR", tmp_path)

    module.main()

    expected = sorted(p.name for p in committed_dir.iterdir() if p.is_file())
    actual = sorted(p.name for p in tmp_path.iterdir() if p.is_file())
    assert actual == expected, f"{module_name}: written files must match committed derived files"
    for name in expected:
        assert (tmp_path / name).read_bytes() == (committed_dir / name).read_bytes(), (
            f"{module_name}: {name} differs from the committed file"
        )
