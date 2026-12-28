"""Maintained benchmark lanes run on CUBRID only (#80).

The scan covers everything that a Make target, the workflow or a benchmark worker can
execute, install or start. Reports, experiments and documentation may still discuss MySQL.
"""

from __future__ import annotations

import importlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
PYTHON_DIR = ROOT / "python"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

emit_benchforge_v2 = cast(Any, importlib.import_module("scripts.emit_benchforge_v2"))
apply_schema = cast(Any, importlib.import_module("scripts.apply_schema"))

EXECUTABLE_PATHS = (
    ".github/workflows",
    "docker",
    "go",
    "Makefile",
    "python",
    "requirements-dev.txt",
    "rust",
    "scenarios",
    "schema",
    "scripts",
    "typescript",
)
# Drivers, images and URLs of other databases. A plain word such as "MySQL" in a comment is fine.
FOREIGN_DATABASE = re.compile(
    r"""
      pymysql | mysqlclient | MySQLdb | mysql2 | go-sql-driver | sqlx-mysql | mysql_async
    | asyncpg | psycopg | lib/pq | jackc/pgx | tokio-postgres
    | \b(?:mysql|mariadb|postgres|postgresql|sqlite)(?:\+\w+)?://
    | \b(?:import|from)\s+(?:sqlite3|aiosqlite)\b | \b(?:better-sqlite3|go-sqlite3|rusqlite)\b
    | \bimage:\s*["']?(?:[\w./-]+/)?(?:mysql|mariadb|postgres)\b
    | \bdocker\s+(?:container\s+)?(?:run|create|pull)\b.*?
       \s(?:[\w./-]+/)?(?:mysql|mariadb|postgres)(?=[\s:@"']|$)
    | \b(?:MYSQL|MARIADB|POSTGRES)_[A-Z]+\b
    """,
    re.VERBOSE | re.IGNORECASE,
)
# Text that names another database only to refuse its results.
ALLOWED = {
    ("scripts/run_provenance.py", "bench_pymysql"),
    ("scripts/emit_benchforge_v2.py", "mysql|mariadb|postgres|psycopg|sqlite|oracle"),
}


def _tracked_files() -> list[Path]:
    """Files under EXECUTABLE_PATHS, without build output that Git ignores."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", *EXECUTABLE_PATHS],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [ROOT / name for name in listed if (ROOT / name).is_file()]


def _foreign_lines(name: str, text: str) -> list[str]:
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for allowed_name, token in ALLOWED:
            if name == allowed_name:
                line = line.replace(token, "")
        if FOREIGN_DATABASE.search(line):
            found.append(f"{name}:{number}: {line.strip()[:120]}")
    return found


def test_executable_files_use_no_other_database() -> None:
    files = _tracked_files()
    names = {path.relative_to(ROOT).as_posix() for path in files}
    # The scan is worthless if a rename silently empties it.
    for expected in (
        ".github/workflows/bench.yml",
        "docker/compose.yml",
        "go/go.mod",
        "Makefile",
        "python/requirements.txt",
        "rust/Cargo.toml",
        "scenarios/point_select.yaml",
        "schema/cubrid_init.sql",
        "scripts/apply_schema.py",
        "typescript/package-lock.json",
        "typescript/package.json",
    ):
        assert expected in names, expected

    found = []
    for path in files:
        found += _foreign_lines(path.relative_to(ROOT).as_posix(), path.read_text("utf-8"))
    assert not found, "another database is reachable from a maintained lane:\n" + "\n".join(found)


@pytest.mark.parametrize(
    "line",
    [
        "import pymysql",
        "PyMySQL>=1.1",
        '"mysql2": "^3.15.2"',
        '_ "github.com/go-sql-driver/mysql"',
        "        image: mysql:8.0",
        "    image: docker.io/library/postgres:17",
        'dsn: "mysql://root@localhost:3306/benchdb"',
        "create_engine('mysql+pymysql://localhost/benchdb')",
        "psycopg[binary]>=3",
        'host=_env("MYSQL_HOST", "localhost"),',
        "docker run -d mysql:8.0",
        "docker run -d --name db -p 5432:5432 docker.io/library/postgres",
        "import sqlite3",
        'create_engine("sqlite:///bench.db")',
    ],
)
def test_scan_finds_another_database(line: str) -> None:
    assert _foreign_lines("python/new_module.py", line)


@pytest.mark.parametrize(
    "line",
    [
        "# The retired MySQL comparison is kept in Git history.",
        "        image: cubrid/cubrid:11.4",
        'dsn: "cubrid://dba:@localhost:33000/benchdb"',
        "docker run -d --name cubrid-bench -p 33000:33000 cubrid/cubrid:11.4",
    ],
)
def test_scan_accepts_cubrid_and_prose(line: str) -> None:
    assert not _foreign_lines("python/new_module.py", line)


@pytest.mark.parametrize("argument", ["--help", "--with-mysql", "extra"])
def test_schema_script_checks_its_arguments_before_it_drops_tables(
    argument: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    applied: list[bool] = []
    monkeypatch.setattr(apply_schema, "apply_cubrid", lambda: applied.append(True))
    with pytest.raises(SystemExit):
        apply_schema.main([argument])
    assert not applied
    assert apply_schema.main([]) == 0
    assert applied == [True]


def test_every_started_database_is_cubrid() -> None:
    compose = yaml.safe_load((ROOT / "docker/compose.yml").read_text(encoding="utf-8"))
    assert set(compose["services"]) == {"cubrid"}
    workflow = yaml.safe_load((ROOT / ".github/workflows/bench.yml").read_text(encoding="utf-8"))
    for name, job in workflow["jobs"].items():
        assert set(job.get("services", {})) <= {"cubrid"}, name


def test_make_targets_leave_other_compose_projects_alone() -> None:
    # Compose names this project after its folder, "docker". Other repositories use the same name,
    # so --remove-orphans would delete their containers.
    assert "--remove-orphans" not in (ROOT / "Makefile").read_text(encoding="utf-8")


def test_every_scenario_target_is_cubrid() -> None:
    scenarios = sorted((ROOT / "scenarios").rglob("*.yaml"))
    assert scenarios
    for path in scenarios:
        targets = yaml.safe_load(path.read_text(encoding="utf-8"))["targets"]
        assert targets, path
        for target in targets:
            assert "cubrid" in target["dsn"].split("://")[0], (path.name, target["name"])


def test_changes_to_every_lane_trigger_this_check() -> None:
    workflow = yaml.safe_load((ROOT / ".github/workflows/bench.yml").read_text(encoding="utf-8"))
    triggers = workflow.get("on", workflow.get(True))
    for event in ("pull_request", "push"):
        paths = set(triggers[event]["paths"])
        for path in EXECUTABLE_PATHS:
            pattern = f"{path}/**" if (ROOT / path).is_dir() else path
            assert pattern in paths, (event, pattern)


# pycubrid stand-in backed by SQLite: the maintained workloads use explicit keys and "?"
# placeholders, so they run unchanged.
FAKE_PYCUBRID = """
import sqlite3


def connect(**kwargs):
    return sqlite3.connect(":memory:")
"""
FAKE_PYMYSQL = 'raise RuntimeError("PyMySQL was imported by a CUBRID benchmark session")\n'


def test_python_session_never_imports_pymysql(tmp_path: Path) -> None:
    for module in ("conftest.py", "bench_pycubrid.py"):
        shutil.copy(PYTHON_DIR / module, tmp_path / module)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    (stubs / "pycubrid.py").write_text(FAKE_PYCUBRID, encoding="utf-8")
    (stubs / "pymysql.py").write_text(FAKE_PYMYSQL, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--benchmark-disable"]
        + ["bench_pycubrid.py"],
        cwd=tmp_path,
        env={"PYTHONPATH": str(stubs), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "5 passed" in result.stdout


def _entry(name: str, module: str) -> dict[str, object]:
    stats = {"min": 1.0, "max": 1.0, "mean": 1.0, "stddev": 0.0, "rounds": 3, "iterations": 1}
    return {"name": name, "fullname": f"{module}::{name}", "stats": {**stats, "ops": 1.0}}


def _emit(tmp_path: Path, database: str, *entries: dict[str, object]) -> tuple[int, str, Path]:
    source, target = tmp_path / "in.json", tmp_path / "out.json"
    source.write_text(json.dumps({"benchmarks": list(entries)}), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/emit_benchforge_v2.py")]
        + ["--input", str(source), "--output", str(target), "--suite-name", "python-tier1"]
        + ["--tier", "tier1", "--language", "python", "--driver", "pycubrid"]
        + ["--database", database],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode, result.stderr, target


def test_cubrid_label_is_refused_for_another_database(tmp_path: Path) -> None:
    cubrid = _entry("test_insert", "bench_pycubrid.py")
    foreign = _entry("test_insert", "bench_pymysql.py")

    code, error, target = _emit(tmp_path, "cubrid", cubrid, foreign)
    assert code == 1
    assert "bench_pymysql.py::test_insert" in error and "bench_pycubrid.py" not in error
    assert not target.exists()

    code, error, target = _emit(tmp_path, "cubrid", cubrid)
    assert code == 0, error
    results = json.loads(target.read_text(encoding="utf-8"))["results"]
    assert [(r["driver"], r["database"]) for r in results] == [("pycubrid", "cubrid")]


def test_workflow_labels_every_result_with_its_database() -> None:
    text = (ROOT / ".github/workflows/bench.yml").read_text(encoding="utf-8")
    assert "mixed" not in text
    assert text.count("--database cubrid") == text.count("scripts/emit_benchforge_v2.py") == 3
