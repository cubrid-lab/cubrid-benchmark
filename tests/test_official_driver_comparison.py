"""official_driver_comparison.py reports a comparison only when both drivers were measured."""

from __future__ import annotations

import copy
import importlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, cast

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

odc = cast(Any, importlib.import_module("official_driver_comparison"))
record = cast(Any, importlib.import_module("cubriddb_build_record"))

COMMIT = "c" * 40
IMAGE = ("cubrid/cubrid:11.4", "sha256:1")
RELEASE_FLAGS = ["GNU C++11 13.3.0 -g -ggdb -O2 -O2 -finline-functions", "GNU C17 13.3.0 -g -O2"]
DEBUG_FLAGS = ["GNU C++11 13.3.0 -g -ggdb -fno-inline", "GNU C17 13.3.0 -g -O2"]
FOUND: dict[str, dict[str, Any]] = {
    "pycubrid": {
        "module": "/venv-a/pycubrid/__init__.py",
        "version": "1.18.0",
        "metadata_version": "1.18.0",
        "commit": None,
        "direct_url": False,
        "python": "CPython 3.12.3",
        "server_build": "11.4.7.1995",
    },
    "cubriddb": {
        "module": "/venv-b/CUBRIDdb/__init__.py",
        "metadata_version": "11.3.0.1",
        "extension_sha256": "e" * 64,
        "build": {
            "ref": "v11.3.0.51",
            "commit": COMMIT,
            "cci_commit": "d" * 40,
            "compiler": "cc 13.3.0",
            "cci_build_type": "RelWithDebInfo",
            "compiler_flags": RELEASE_FLAGS,
            "extension_sha256": "e" * 64,
        },
        "python": "CPython 3.12.3",
        "server_build": "11.4.7.1995",
    },
}


def _trial(side: str, number: int, prepared: bool) -> dict[str, Any]:
    ns = (2_000_000 if side == "pycubrid" else 1_000_000) + number * 1000
    cases = [*odc.CASES, *(odc.PREPARED if prepared and side == "pycubrid" else ())]
    return {
        "metadata": {
            "label": side,
            "trial": number,
            "quick": False,
            "driver": {
                "driver": "pycubrid" if side == "pycubrid" else "CUBRIDdb",
                "module_path": FOUND[side]["module"],
                "version": FOUND[side]["metadata_version"],
                "commit": "pypi:1.18.0" if side == "pycubrid" else COMMIT,
            },
            "server": {"host": "localhost", "port": 33000, "db": "testdb"},
            "seed_rows": 10_000,
            "cases": "all",
            "transaction_mode": "autocommit=False",
            "environment": {
                "python": "CPython 3.12.3",
                "cpu": "cpu",
                "cpu_count": 4,
                "kernel": "6.0",
                "os": "Linux",
                "loadavg_at_start": [0.5, 0.5, 0.5],
            },
            "ru_maxrss_kb": 40_960,
        },
        "results": {case: {"samples_ns": [ns, ns + 10, ns + 20]} for case in cases},
        "concurrency": [
            {
                "mode": "sync-threads",
                "concurrency": workers,
                "queries_per_round": 200 * workers,
                "round_wall": {"samples_ns": [ns * 100, ns * 101]},
                "query_latency": {"stats": {"median_ms": 0.5, "p95_ms": 0.9}},
            }
            for workers in odc.WORKERS
        ],
        "memory": {},
    }


Change = Callable[[dict[str, dict[str, Any]]], None]


def _run(tmp_path: Path, change: Change | None = None, prepared: bool = False) -> Path:
    raw = tmp_path / "run" / "raw"
    raw.mkdir(parents=True)
    files: dict[str, dict[str, Any]] = {
        f"{side}_t{n}.json": _trial(side, n, prepared) for side in odc.SIDES for n in (1, 2, 3)
    }
    files["drivers.json"] = {
        "found": copy.deepcopy(FOUND),
        "trials": 3,
        "prepared_batch": prepared,
        "expected": {"pycubrid": "1.18.0", "cubriddb": COMMIT},
    }
    if change:
        change(files)
    for name, payload in files.items():
        (raw / name).write_text(json.dumps(payload), encoding="utf-8")
    return raw.parent


def _report(run_dir: Path) -> dict[str, Any]:
    return json.loads((run_dir / "derived" / "comparison.json").read_text(encoding="utf-8"))


def test_complete_run_reports_time_ratios_and_exclusions(tmp_path: Path) -> None:
    run_dir = _run(tmp_path, prepared=True)
    assert odc.main(["report", str(run_dir)]) == 0
    report = _report(run_dir)
    assert report["status"] == "measured"
    assert set(report["cases"]) == set(odc.CASES)
    pair = report["cases"]["select_pk"]
    assert pair["time_ratio"] == pytest.approx(2.0, rel=0.01)
    assert pair["trial_medians_overlap"] is False
    assert report["concurrency"]["8"]["throughput_ratio"] == pytest.approx(0.5, rel=0.01)
    assert {e["case"] for e in report["excluded"]} >= {"asyncio", "Python heap peak"}
    assert len(report["raw_sha256"]) == 7
    text = (run_dir / "derived" / "comparison.md").read_text(encoding="utf-8")
    assert COMMIT in text and "11.4.7.1995" in text and "## Not compared" in text
    assert "CCI build type `RelWithDebInfo`" in text and f"`{RELEASE_FLAGS[0]}`" in text


def test_prepared_batch_is_a_separate_table(tmp_path: Path) -> None:
    run_dir = _run(tmp_path, prepared=True)
    odc.main(["report", str(run_dir)])
    report = _report(run_dir)
    assert not set(report["cases"]) & set(report["prepared_batch"])
    assert set(report["prepared_batch"]) == set(odc.PREPARED)

    plain = _run(tmp_path / "plain")
    odc.main(["report", str(plain)])
    assert _report(plain)["prepared_batch"] == {}
    assert "prepared=True" not in (plain / "derived" / "comparison.md").read_text(encoding="utf-8")


def _set(name: str, *keys: str, value: Any) -> Change:
    def change(files: dict[str, dict[str, Any]]) -> None:
        target = files[name]
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value

    return change


def _worker(*keys: str, value: Any) -> Change:
    """Change the entry for one worker in one CUBRIDdb trial."""

    def change(files: dict[str, dict[str, Any]]) -> None:
        entry = files["cubriddb_t1.json"]["concurrency"][0]
        _set("entry", *keys, value=value)({"entry": entry})

    return change


@pytest.mark.parametrize(
    "samples",
    [[-5, 10], [0], ["5"], [True], [float("nan")], [-(10**309)], [10**309], {"a": 1}],
)
def test_samples_must_be_positive_durations(tmp_path: Path, samples: Any) -> None:
    change = _set("cubriddb_t1.json", "results", "select_pk", "samples_ns", value=samples)
    run_dir = _run(tmp_path, change)
    assert odc.main(["report", str(run_dir)]) == 1
    assert _report(run_dir)["problems"] == ["cubriddb trial 1: no valid samples for select_pk"]


def test_a_refused_report_replaces_an_earlier_measured_one(tmp_path: Path) -> None:
    run_dir = _run(tmp_path)
    assert odc.main(["report", str(run_dir)]) == 0
    trial = run_dir / "raw" / "cubriddb_t1.json"
    data = json.loads(trial.read_text(encoding="utf-8"))
    data["concurrency"][0]["round_wall"]["samples_ns"] = []
    trial.write_text(json.dumps(data), encoding="utf-8")
    assert odc.main(["report", str(run_dir)]) == 1
    assert _report(run_dir)["status"] == "not_measured"


def _second_entry_without_samples(files: dict[str, dict[str, Any]]) -> None:
    """Put an empty entry before the valid one for the same number of workers."""
    entries = files["cubriddb_t1.json"]["concurrency"]
    empty = copy.deepcopy(entries[0])
    empty["round_wall"]["samples_ns"] = []
    entries.insert(0, empty)


BUILD = ("drivers.json", "found", "cubriddb", "build")


def _without(*keys: str) -> Change:
    def change(files: dict[str, dict[str, Any]]) -> None:
        target = files["drivers.json"]
        for key in keys[:-1]:
            target = target[key]
        del target[keys[-1]]

    return change


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_second_entry_without_samples, "no valid samples for 1 workers"),
        (_without("found", "cubriddb", "metadata_version"), "drivers.json is incomplete"),
        (_without("found", "pycubrid", "commit"), "drivers.json is incomplete"),
        (_without("found", "cubriddb", "build", "ref"), "drivers.json is incomplete"),
        (_without("found", "cubriddb", "build", "compiler"), "drivers.json is incomplete"),
        (
            _without("found", "cubriddb", "build", "cci_build_type"),
            "build type of CUBRIDdb was not recorded",
        ),
        (_set(*BUILD, "cci_build_type", value="Debug"), "build type of CUBRIDdb is Debug"),
        (_without("found", "cubriddb", "build", "compiler_flags"), "not record its compiler flags"),
        (_set(*BUILD, "compiler_flags", value=DEBUG_FLAGS), "without optimization: GNU C++11"),
        (_set("drivers.json", "trials", value="3"), "drivers.json is incomplete"),
        (_set("drivers.json", "found_after", value=None), "interrupted"),
        (_worker("queries_per_round", value=1), "no valid samples for 1 workers"),
        (
            _set(
                "cubriddb_t1.json", "metadata", "environment", "loadavg_at_start", value=[10**400]
            ),
            "a trial file is incomplete",
        ),
        (lambda f: f.pop("cubriddb_t2.json"), "cubriddb: trials [1, 3]"),
        (
            lambda f: [f.pop(f"cubriddb_t{n}.json") for n in (1, 2, 3)],
            "cubriddb: trials [], expected 1 to 3",
        ),
        (lambda f: f["cubriddb_t1.json"]["results"].pop("fetchall_10000"), "fetchall_10000"),
        (_set("pycubrid_t1.json", "results", "select_pk", "samples_ns", value=[]), "select_pk"),
        (_set("cubriddb_t1.json", "concurrency", value=[]), "workers"),
        (_set("cubriddb_t1.json", "metadata", "quick", value=True), "--quick"),
        (
            _set("cubriddb_t1.json", "metadata", "driver", "driver", value="pycubrid"),
            "measured pycubrid",
        ),
        (
            _set("cubriddb_t1.json", "metadata", "driver", "module_path", value="/other"),
            "driver module_path /other, identified /venv-b",
        ),
        (
            _set("cubriddb_t1.json", "metadata", "environment", "python", value="CPython 3.13.0"),
            "one Python",
        ),
        (
            _set("drivers.json", "found", "cubriddb", "python", value="CPython 3.13.0"),
            "cubriddb trial 1: ran on CPython 3.12.3, identified CPython 3.13.0",
        ),
        (_set("cubriddb_t1.json", "metadata", "server", "port", value=1), "one server"),
        (_set("cubriddb_t1.json", "metadata", "seed_rows", value=10), "one seed rows"),
        (
            _set("cubriddb_t1.json", "metadata", "transaction_mode", value="autocommit"),
            "one transaction policy",
        ),
        (
            _set("pycubrid_t2.json", "metadata", "driver", "version", value="1.17.0"),
            "pycubrid trial 2: driver version 1.17.0, identified 1.18.0",
        ),
        (
            _set("cubriddb_t2.json", "metadata", "driver", "commit", value="f" * 40),
            "cubriddb trial 2: driver commit",
        ),
        (_set("drivers.json", "trials", value=1), "at least 3"),
        (_set("drivers.json", "trials", value="many"), "drivers.json is incomplete"),
        (lambda f: f["drivers.json"].clear(), "drivers.json is incomplete"),
        (lambda f: f.pop("drivers.json"), "drivers.json is missing"),
        (lambda f: f["cubriddb_t1.json"].clear(), "cubriddb: a trial file is incomplete"),
        (lambda f: f["cubriddb_t1.json"].pop("results"), "a trial file is incomplete"),
        (_worker("round_wall", "samples_ns", value=[]), "no valid samples for 1 workers"),
        (_worker("round_wall", "samples_ns", value=[0]), "no valid samples for 1 workers"),
        (_worker("query_latency", "stats", value={}), "a trial file is incomplete"),
        (_set("drivers.json", "expected", "pycubrid", value="1.17.0"), "expected 1.17.0"),
        (
            _set("drivers.json", "found", "cubriddb", "server_build", value="10.2"),
            "one server_build",
        ),
        (_set("drivers.json", "found_after", value={}), "changed while the trials ran"),
    ],
)
def test_incomplete_or_unlike_runs_are_not_measured(
    tmp_path: Path, change: Change, reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    run_dir = _run(tmp_path, change)
    assert odc.main(["report", str(run_dir)]) == 1
    report = _report(run_dir)
    assert report["status"] == "not_measured"
    assert any(reason in problem for problem in report["problems"]), report["problems"]
    assert "cases" not in report
    text = (run_dir / "derived" / "comparison.md").read_text(encoding="utf-8")
    assert "not measured" in text and "ratio" not in text
    assert "NOT MEASURED" in capsys.readouterr().err


def test_truncated_trial_is_not_measured(tmp_path: Path) -> None:
    run_dir = _run(tmp_path)
    (run_dir / "raw" / "cubriddb_t1.json").write_text("{", encoding="utf-8")
    assert odc.main(["report", str(run_dir)]) == 1
    assert _report(run_dir)["problems"] == ["cubriddb_t1.json is missing or not valid JSON"]


@pytest.mark.parametrize(
    ("side", "change", "expected", "reason"),
    [
        ("cubriddb", {"build": None}, "1.18.0", "no cubriddb-build.json"),
        ("cubriddb", {"extension_sha256": "f" * 64}, "1.18.0", "not the one the build recorded"),
        ("pycubrid", {"direct_url": True}, "1.18.0", "not installed from the package index"),
        ("pycubrid", {"commit": "a" * 40}, "b" * 40, "expected commit"),
        ("pycubrid", {"metadata_version": "1.17.0"}, "1.18.0", "is not the installed"),
    ],
)
def test_unverified_drivers_are_refused(
    side: str, change: dict[str, Any], expected: str, reason: str
) -> None:
    found = copy.deepcopy(FOUND)
    found[side].update(change)
    problems = odc.identity_problems(found, expected, COMMIT)
    assert any(reason in problem for problem in problems), problems


def test_build_type_and_flags_are_read_from_the_build() -> None:
    cache = "//Build type (default Debug)\nCMAKE_BUILD_TYPE:STRING={}\nCMAKE_AR:FILEPATH=/ar\n"
    assert record.cmake_build_type(cache.format("Debug")) == "Debug"
    assert record.cmake_build_type("CMAKE_AR:FILEPATH=/ar\n") is None

    line = "    <d>   DW_AT_producer    : (indirect string, offset: 0x1756): {}\n"
    dump = "".join(line.format(unit) for unit in [*RELEASE_FLAGS, RELEASE_FLAGS[0]])
    assert record.compiler_flags(dump) == RELEASE_FLAGS
    assert record.compiler_flags("") == []


def test_only_an_optimized_release_build_has_no_problems() -> None:
    assert record.build_problems("RelWithDebInfo", RELEASE_FLAGS) == []
    assert record.build_problems("RelWithDebInfo", [])
    assert record.build_problems("RelWithDebInfo", ["GNU C17 -O2 -O0"])
    assert record.build_problems("Debug", RELEASE_FLAGS)
    assert len(record.build_problems(None, DEBUG_FLAGS)) == 2


def test_debug_build_leaves_no_run_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    found = copy.deepcopy(FOUND)
    found["cubriddb"]["build"].update(cci_build_type="Debug", compiler_flags=DEBUG_FLAGS)
    monkeypatch.setattr(odc, "probe", lambda python, side, server: found[side])
    monkeypatch.setattr(odc, "container_image", lambda *a: IMAGE)
    assert odc.main(_run_args(tmp_path)) == 1
    assert "build type of CUBRIDdb is Debug" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_source_build_is_accepted_by_its_commit() -> None:
    found = copy.deepcopy(FOUND)
    found["pycubrid"].update(commit="a" * 40, direct_url=True)
    assert odc.identity_problems(found, "a" * 40, COMMIT) == []


def _run_args(tmp_path: Path, *extra: str) -> list[str]:
    missing = str(tmp_path / "no-python")
    return [
        "run",
        "--pycubrid-python",
        missing,
        "--pycubrid",
        "1.18.0",
        "--cubriddb-python",
        missing,
        "--cubriddb-commit",
        COMMIT,
        "--cubrid-container",
        "none",
        "--out-dir",
        str(tmp_path / "out"),
        *extra,
    ]


def test_missing_driver_leaves_no_run_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(odc, "container_image", lambda *a: IMAGE)
    assert odc.main(_run_args(tmp_path)) == 1
    assert "could not run" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_missing_official_driver_is_not_a_pycubrid_only_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def probe(python: str, side: str, server: object) -> dict[str, Any]:
        if side == "cubriddb":
            raise odc.NotMeasured(["cubriddb: the driver could not be loaded"])
        return FOUND[side]

    monkeypatch.setattr(odc, "probe", probe)
    monkeypatch.setattr(odc, "container_image", lambda *a: IMAGE)
    assert odc.main(_run_args(tmp_path)) == 1
    assert "cubriddb: the driver could not be loaded" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_existing_run_folder_is_never_reused(tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    assert odc.main(_run_args(tmp_path)) == 2


def test_failed_trial_still_drops_the_tables_and_reports_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    class Done:
        returncode = 1

    monkeypatch.setattr(odc, "probe", lambda python, side, server: copy.deepcopy(FOUND[side]))
    monkeypatch.setattr(odc, "container_image", lambda name, host, port: IMAGE)
    monkeypatch.setattr(odc, "_write_run_yaml", lambda *a: None)
    monkeypatch.setattr(
        odc.subprocess, "run", lambda command, **kw: (calls.append(command), Done())[1]
    )
    assert odc.main(_run_args(tmp_path)) == 1
    assert len(calls) == 2 and calls[-1][-1] == "--drop-tables"
    assert _report(tmp_path / "out")["status"] == "not_measured"


def test_last_trial_that_fails_after_writing_its_file_is_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(command: list[str], **kw: Any) -> Any:
        if "--trial" not in command:
            return SimpleNamespace(returncode=0)
        number = int(command[command.index("--trial") + 1])
        output = Path(command[command.index("--output") + 1])
        side = output.name.split("_")[0]
        output.write_text(json.dumps(_trial(side, number, False)), encoding="utf-8")
        return SimpleNamespace(returncode=int((side, number) == failing))

    monkeypatch.setattr(odc, "probe", lambda python, side, server: copy.deepcopy(FOUND[side]))
    monkeypatch.setattr(odc, "container_image", lambda name, host, port: IMAGE)
    monkeypatch.setattr(odc, "_write_run_yaml", lambda *a: None)
    monkeypatch.setattr(odc.subprocess, "run", run)

    for name, failing, status in (("good", None, 0), ("bad", ("cubriddb", 3), 1)):
        folder = tmp_path / name
        folder.mkdir()
        assert odc.main(_run_args(folder, "--trials", "3")) == status
        assert odc.main(["report", str(folder / "out")]) == status


def test_probe_timeout_does_not_reveal_the_password(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(command: list[str], **kw: Any) -> None:
        raise odc.subprocess.TimeoutExpired(command, kw["timeout"])

    monkeypatch.setattr(odc.subprocess, "run", run)
    server = {"host": "localhost", "port": 1, "db": "testdb", "user": "dba", "password": "s3cret"}
    with pytest.raises(odc.NotMeasured) as caught:
        odc.probe("python", "cubriddb", server)
    assert caught.value.problems == ["cubriddb: no answer within 60 seconds"]


def _docker(monkeypatch: pytest.MonkeyPatch, **answers: str) -> None:
    replies = {
        "{{.Config.Image}}": "cubrid/cubrid:11.4",
        "{{.Image}}": "sha256:1",
        "{{.Id}}": "sha256:1",
        "{{json .NetworkSettings.Ports}}": json.dumps(
            {"33000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "33114"}], "1523/tcp": None}
        ),
    }
    for key, value in answers.items():
        replies[{"used": "{{.Image}}", "tagged": "{{.Id}}", "ports": list(replies)[3]}[key]] = value
    monkeypatch.setattr(
        odc.run_provenance, "_run", lambda *command: replies[command[command.index("--format") + 1]]
    )


def test_container_image_is_the_one_behind_the_measured_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _docker(monkeypatch)
    assert odc.container_image("bench", "127.0.0.1", 33114) == IMAGE
    for host, port in (("127.0.0.1", 33000), ("db.example.com", 33114), ("::1", 33114)):
        with pytest.raises(odc.NotMeasured, match="does not publish"):
            odc.container_image("bench", host, port)


def test_containers_on_other_loopback_addresses_are_told_apart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for bound, accepted in (
        ("127.0.0.1", ("127.0.0.1",)),
        ("127.0.0.2", ()),
        ("::1", ("::1",)),
        ("0.0.0.0", ("127.0.0.1",)),
        ("::", ("::1",)),
    ):
        ports = {"33000/tcp": [{"HostIp": bound, "HostPort": "33114"}]}
        _docker(monkeypatch, ports=json.dumps(ports))
        for host in ("127.0.0.1", "::1", "localhost"):
            if host in accepted:
                assert odc.container_image("bench", host, 33114) == IMAGE
            else:
                with pytest.raises(odc.NotMeasured, match="does not publish"):
                    odc.container_image("bench", host, 33114)


@pytest.mark.parametrize(
    "answers", [{"used": "", "tagged": ""}, {"tagged": "sha256:2"}, {"used": ""}]
)
def test_unknown_image_ids_are_refused(
    monkeypatch: pytest.MonkeyPatch, answers: dict[str, str]
) -> None:
    _docker(monkeypatch, **answers)
    with pytest.raises(odc.NotMeasured, match="cannot tell which image"):
        odc.container_image("bench", "127.0.0.1", 33114)


def test_unpublished_container_port_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    for ports in ("", "null", "{}", '{"33000/tcp": null}'):
        _docker(monkeypatch, ports=ports)
        with pytest.raises(odc.NotMeasured, match="does not publish"):
            odc.container_image("bench", "127.0.0.1", 33114)


def _identity() -> dict[str, object]:
    identity: dict[str, object] = {key: "x" for key in odc.run_provenance.IDENTITY_KEYS}
    identity["data_count"] = 10_000
    return identity


def _write_run(
    monkeypatch: pytest.MonkeyPatch,
    out: Path,
    found: dict[str, dict[str, Any]],
    *extra: str,
    status: str = "measured",
) -> str:
    seen: list[Any] = []
    monkeypatch.setattr(odc, "cmd_run", lambda args: (seen.append(args), 0)[1])
    odc.main([*_run_args(out.parent), *extra])
    monkeypatch.setattr(odc.run_provenance, "capture_identity", lambda *a: _identity())
    (out / "derived").mkdir(parents=True)
    report = json.dumps({"status": status})
    (out / "derived" / "comparison.json").write_text(report, encoding="utf-8")
    odc._write_run_yaml(seen[0], out, found, "cubrid/cubrid:11.4")
    return (out / "run.yaml").read_text(encoding="utf-8")


def test_run_record_has_the_lifecycle_host_and_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    first = _write_run(
        monkeypatch, runs / "a", copy.deepcopy(FOUND), "--password", "s3cret", "--prepared-batch"
    )
    assert "role: baseline\narm: baseline\ncompares_to: null\n" in first
    assert "host:\n  hostname: " in first and "  memory_gb: " in first
    assert "s3cret" not in first and "<password>" in first
    assert "--cubriddb-commit " + COMMIT in first and "--prepared-batch" in first
    assert "--port 33000" in first

    repeat = _write_run(monkeypatch, runs / "b", copy.deepcopy(FOUND))
    assert 'role: candidate\narm: baseline\ncompares_to: "a"\n' in repeat

    newer = copy.deepcopy(FOUND)
    newer["pycubrid"]["version"] = "1.19.0"
    changed = _write_run(monkeypatch, runs / "c", newer)
    assert 'role: candidate\narm: candidate\ncompares_to: "a"\n' in changed


def test_shared_host_does_not_claim_a_fixed_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    first = _write_run(monkeypatch, runs / "a", copy.deepcopy(FOUND), "--shared-host", "cloud-vm")
    assert '  host_class: "shared:cloud-vm:a"\n' in first
    assert '  cubriddb_cci_build_type: "RelWithDebInfo"\n' in first
    second = _write_run(monkeypatch, runs / "b", copy.deepcopy(FOUND), "--shared-host", "cloud-vm")
    assert "role: baseline\narm: baseline\ncompares_to: null\n" in second

    with pytest.raises(SystemExit):
        odc.main(_run_args(tmp_path, "--shared-host", "x", "--fixed-host", "y"))


def test_only_a_measured_run_becomes_the_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    _write_run(monkeypatch, runs / "a", copy.deepcopy(FOUND), status="not_measured")
    retry = _write_run(monkeypatch, runs / "b_초기", copy.deepcopy(FOUND))
    assert "role: baseline\narm: baseline\ncompares_to: null\n" in retry
    later = _write_run(monkeypatch, runs / "c", copy.deepcopy(FOUND))
    assert odc._top_level(later)["compares_to"] == "b_초기"


def test_password_goes_only_to_the_named_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any) -> str:
        raise odc.NotMeasured(["container does not publish CUBRID"])

    monkeypatch.setattr(odc, "container_image", refuse)
    monkeypatch.setattr(odc, "probe", lambda *a: pytest.fail("a driver connected"))
    assert odc.main(_run_args(tmp_path)) == 1
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "after", [None, ("cubrid/cubrid:11.4", "sha256:2")], ids=["unknown", "replaced"]
)
def test_image_that_changes_during_the_trials_is_not_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, after: tuple[str, str] | None
) -> None:
    def run(command: list[str], **kw: Any) -> Any:
        if "--trial" in command:
            number = int(command[command.index("--trial") + 1])
            output = Path(command[command.index("--output") + 1])
            trial = _trial(output.name.split("_")[0], number, False)
            output.write_text(json.dumps(trial), encoding="utf-8")
        return SimpleNamespace(returncode=0)

    seen: list[str] = []

    def image(name: str, host: str, port: int) -> tuple[str, str]:
        seen.append(name)
        if len(seen) == 1:
            return IMAGE
        if after is None:
            raise odc.NotMeasured(["cannot tell which image the container runs"])
        return after

    monkeypatch.setattr(odc, "probe", lambda python, side, server: copy.deepcopy(FOUND[side]))
    monkeypatch.setattr(odc, "container_image", image)
    monkeypatch.setattr(odc, "_write_run_yaml", lambda *a: None)
    monkeypatch.setattr(odc.subprocess, "run", run)
    assert odc.main(_run_args(tmp_path, "--trials", "3")) == 1
    assert _report(tmp_path / "out")["status"] == "not_measured"
    assert odc.main(["report", str(tmp_path / "out")]) == 1
