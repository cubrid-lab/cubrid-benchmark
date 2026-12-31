"""Experiment and run identifiers must match their folder names."""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import Any, cast

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parent.parent
EXPERIMENTS = ROOT / "experiments"
sys.path.insert(0, str(ROOT / "scripts"))
compare_runs = cast(Any, importlib.import_module("compare_runs"))

VALID_STATUSES = {"active", "completed", "archived"}
RUN_ID_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}_")


def _experiment_dirs() -> list[Path]:
    return sorted(p for p in EXPERIMENTS.iterdir() if p.is_dir() and p.name != "_template")


@pytest.mark.parametrize("experiment_dir", _experiment_dirs(), ids=lambda p: p.name)
def test_experiment_id_and_status_match_folder(experiment_dir: Path) -> None:
    path = experiment_dir / "experiment.yaml"
    meta = yaml.safe_load(path.read_text(encoding="utf-8"))

    assert meta.get("id") == experiment_dir.name, f"{path}: id must equal folder name"
    assert meta.get("status") in VALID_STATUSES, f"{path}: unexpected status {meta.get('status')!r}"


@pytest.mark.parametrize("experiment_dir", _experiment_dirs(), ids=lambda p: p.name)
def test_run_metadata_matches_folder_and_readme(experiment_dir: Path) -> None:
    readme_path = experiment_dir / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else ""

    for run_yaml in sorted((experiment_dir / "runs").glob("*/run.yaml")):
        run_id = run_yaml.parent.name
        meta = yaml.safe_load(run_yaml.read_text(encoding="utf-8"))

        assert meta.get("run_id") == run_id, f"{run_yaml}: run_id must equal folder name"
        assert RUN_ID_PATTERN.match(run_id), f"{run_yaml}: run folder must start with a date"
        assert run_id in readme, f"{readme_path}: missing run {run_id}"

        identity = meta.get("comparison_identity")
        if identity:
            expected = compare_runs.derive_comparable_group(identity)
            assert meta.get("comparable_group") == expected, (
                f"{run_yaml}: comparable_group must match derive_comparable_group()"
            )
