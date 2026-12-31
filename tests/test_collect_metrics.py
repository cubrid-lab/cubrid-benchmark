"""collect_metrics.py: what the peak-RSS fields mean, and when they must say "unavailable"."""

from __future__ import annotations

import errno
import importlib
import json
import math
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
collect_metrics = cast(Any, importlib.import_module("collect_metrics"))


class TestMemoryMetrics:
    def test_fresh_wrapper_reports_the_child_peak_on_linux(self) -> None:
        memory = collect_metrics.memory_metrics(0, 215652, "linux")

        assert memory["child_peak_rss_kb"] == 215652
        assert memory["ru_maxrss_unit"] == "KiB"
        assert memory["measured_children"] == 1
        assert "child_peak_rss_unavailable" not in memory
        assert memory["peak_rss_delta_kb"] == 215652  # deprecated alias agrees here

    def test_earlier_child_high_water_mark_is_not_a_zero_cost_child(self) -> None:
        # A 200 MiB child ran first; the measured 50 MiB child leaves the mark unchanged.
        memory = collect_metrics.memory_metrics(215656, 215656, "linux")

        assert memory["child_peak_rss_kb"] is None
        assert "fresh collect_metrics.py process" in memory["child_peak_rss_unavailable"]
        assert memory["peak_rss_delta_kb"] == 0  # the misleading old value, kept only as alias

    def test_macos_bytes_are_converted_to_kib(self) -> None:
        memory = collect_metrics.memory_metrics(0, 64 * 1024 * 1024, "darwin")

        assert memory["ru_maxrss_unit"] == "bytes"
        assert memory["child_peak_rss_kb"] == 64 * 1024
        assert memory["rusage_children_after_kb"] == 64 * 1024

    def test_unknown_platform_unit_is_unavailable(self) -> None:
        memory = collect_metrics.memory_metrics(0, 1234, "sunos5")

        assert memory["child_peak_rss_kb"] is None
        assert memory["peak_rss_delta_kb"] is None
        assert "unit is unknown" in memory["child_peak_rss_unavailable"]


def _reject_non_finite_constant(token: str) -> Any:
    raise AssertionError(f"non-standard JSON constant: {token}")


def _finite_float(token: str) -> float:
    value = float(token)
    assert math.isfinite(value), f"non-finite JSON number: {token}"
    return value


def _strict_json_loads(text: str) -> Any:
    return json.loads(text, parse_constant=_reject_non_finite_constant, parse_float=_finite_float)


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    before: int,
    after: int,
    returncode: int,
    result: str | bytes | None,
    stale: str | None = None,
) -> tuple[int, dict[str, Any]]:
    result_path = tmp_path / "result.json"
    if stale is not None:
        result_path.write_text(stale, encoding="utf-8")

    def fake_run(cmd: list[str], check: bool) -> SimpleNamespace:
        if isinstance(result, bytes):
            result_path.write_bytes(result)
        elif result is not None:
            result_path.write_text(result, encoding="utf-8")
        return SimpleNamespace(returncode=returncode)

    readings = iter([SimpleNamespace(ru_maxrss=before), SimpleNamespace(ru_maxrss=after)])
    monkeypatch.setattr(collect_metrics.resource, "getrusage", lambda who: next(readings))
    monkeypatch.setattr(collect_metrics.subprocess, "run", fake_run)
    monkeypatch.setattr(collect_metrics.sys, "platform", "linux")
    metrics_path = tmp_path / "metrics.json"
    rc = collect_metrics.main(
        ["--result-json", str(result_path), "--metrics-json", str(metrics_path), "--", "true"]
    )
    return rc, _strict_json_loads(metrics_path.read_text(encoding="utf-8"))


class TestWrapper:
    def test_success_with_result(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        rc, payload = _run(
            tmp_path, monkeypatch, before=0, after=900, returncode=0, result='{"benchmarks": []}'
        )

        assert rc == 0
        assert payload["result_status"] == "ok"
        assert payload["metrics"]["memory"]["child_peak_rss_kb"] == 900

    def test_command_failure_status_is_kept(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rc, payload = _run(tmp_path, monkeypatch, before=0, after=900, returncode=5, result=None)

        assert rc == 5
        assert payload["metrics"]["returncode"] == 5
        assert payload["result_status"] == "missing"

    @pytest.mark.parametrize(
        ("result", "status"),
        [(None, "missing"), ("{oops", "invalid_json"), (b"\xff\xfe{", "invalid_json")],
    )
    def test_successful_command_without_valid_result_fails(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        result: str | bytes | None,
        status: str,
    ) -> None:
        rc, payload = _run(tmp_path, monkeypatch, before=0, after=900, returncode=0, result=result)

        assert rc == collect_metrics.EXIT_RESULT_MISSING
        assert payload["result_status"] == status

    @pytest.mark.parametrize(
        ("result", "non_finite"),
        [
            ('{"benchmarks": [{"stats": {"max": NaN}}]}', "NaN"),
            ('{"benchmarks": [{"stats": {"max": Infinity}}]}', "Infinity"),
            ('{"benchmarks": [{"stats": {"min": -Infinity}}]}', "-Infinity"),
            ('{"benchmarks": [{"stats": {"max": 1e999}}]}', "1e999"),
        ],
    )
    def test_non_finite_result_is_rejected_and_metrics_are_strict_json(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        result: str,
        non_finite: str,
    ) -> None:
        rc, payload = _run(tmp_path, monkeypatch, before=0, after=900, returncode=0, result=result)

        assert rc == collect_metrics.EXIT_RESULT_MISSING
        assert payload["result_status"] == "invalid_json"
        assert payload["result"] == {}
        assert non_finite in payload["result_error"]

    def test_child_failure_with_non_finite_result_keeps_its_exit_code(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rc, payload = _run(
            tmp_path,
            monkeypatch,
            before=0,
            after=900,
            returncode=5,
            result='{"benchmarks": [{"stats": {"max": NaN}}]}',
        )

        assert rc == 5
        assert payload["metrics"]["returncode"] == 5
        assert payload["result_status"] == "invalid_json"
        assert payload["result"] == {}

    def test_finite_result_is_preserved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        result = '{"benchmarks": [{"name": "select", "value": 12.5, "max": 1e308}]}'
        rc, payload = _run(tmp_path, monkeypatch, before=0, after=900, returncode=0, result=result)

        assert rc == 0
        assert payload["result_status"] == "ok"
        assert payload["result"] == {
            "benchmarks": [{"name": "select", "value": 12.5, "max": 1e308}]
        }

    def test_stale_result_from_an_earlier_run_is_not_accepted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rc, payload = _run(
            tmp_path,
            monkeypatch,
            before=0,
            after=900,
            returncode=0,
            result=None,
            stale='{"benchmarks": ["old"]}',
        )

        assert rc == collect_metrics.EXIT_RESULT_MISSING
        assert payload["result_status"] == "missing"
        assert payload["result"] == {}

    def test_reused_wrapper_reports_unavailable(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rc, payload = _run(
            tmp_path, monkeypatch, before=5000, after=5000, returncode=0, result="{}"
        )

        assert rc == 0
        assert payload["metrics"]["memory"]["child_peak_rss_kb"] is None
        assert "unavailable" in capsys.readouterr().err


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_write_json_rejects_non_finite_values(tmp_path: Path, value: float) -> None:
    metrics_path = tmp_path / "metrics.json"

    with pytest.raises(ValueError):
        collect_metrics._write_json(metrics_path, {"value": value})

    assert not metrics_path.exists()


@pytest.mark.parametrize("alias", ["same", "relative", "symlink"])
def test_aliased_metrics_path_is_rejected_before_the_command_runs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    alias: str,
) -> None:
    # Writing the metrics wrapper to the result path would replace the raw benchmark artifact.
    result_path = tmp_path / "result.json"
    result_path.write_text('{"benchmarks": [{"name": "kept"}]}', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    if alias == "same":
        result_arg, metrics_arg = str(result_path), str(result_path)
    elif alias == "relative":
        result_arg, metrics_arg = str(result_path), "./result.json"
    else:
        (tmp_path / "link.json").symlink_to(result_path)
        result_arg, metrics_arg = str(result_path), str(tmp_path / "link.json")

    def must_not_run(cmd: list[str], check: bool) -> SimpleNamespace:
        raise AssertionError("the benchmark command must not start")

    monkeypatch.setattr(collect_metrics.subprocess, "run", must_not_run)

    rc = collect_metrics.main(
        ["--result-json", result_arg, "--metrics-json", metrics_arg, "--", "true"]
    )

    assert rc == 2
    assert result_path.read_text(encoding="utf-8") == '{"benchmarks": [{"name": "kept"}]}'
    err = capsys.readouterr().err
    assert "--metrics-json" in err
    assert "same file as --result-json" in err


def _resolve_raising_on_loops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make Path.resolve raise RuntimeError on a symlink loop, as Python 3.11 and 3.12 do."""
    original = Path.resolve

    def resolve(self: Path, strict: bool = False) -> Path:
        try:
            return original(self, strict=True)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise RuntimeError(f"Symlink loop from {str(self)!r}") from exc
        return original(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve)


@pytest.mark.parametrize("resolve", ["this_python", "raises_like_3_11"])
def test_self_referential_stale_result_is_removed_and_the_command_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, resolve: str
) -> None:
    # A stale result.json that links to itself cannot be resolved, but the metrics path is a
    # different file, so the stale link is removed and the command writes a fresh result.
    result_path = tmp_path / "result.json"
    result_path.symlink_to(result_path)
    if resolve == "raises_like_3_11":
        _resolve_raising_on_loops(monkeypatch)

    def fake_run(cmd: list[str], check: bool) -> SimpleNamespace:
        result_path.write_text('{"benchmarks": []}', encoding="utf-8")
        return SimpleNamespace(returncode=0)

    readings = iter([SimpleNamespace(ru_maxrss=0), SimpleNamespace(ru_maxrss=100)])
    monkeypatch.setattr(collect_metrics.resource, "getrusage", lambda who: next(readings))
    monkeypatch.setattr(collect_metrics.subprocess, "run", fake_run)
    monkeypatch.setattr(collect_metrics.sys, "platform", "linux")
    metrics_path = tmp_path / "metrics.json"

    rc = collect_metrics.main(
        ["--result-json", str(result_path), "--metrics-json", str(metrics_path), "--", "true"]
    )

    assert rc == 0
    assert not result_path.is_symlink()
    assert json.loads(metrics_path.read_text(encoding="utf-8"))["result_status"] == "ok"


@pytest.mark.parametrize("resolve", ["this_python", "raises_like_3_11"])
def test_metrics_symlink_into_a_result_loop_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    resolve: str,
) -> None:
    # result.json and metrics.json link to each other. Once the stale result link was removed,
    # metrics.json would point at the path the command writes, and writing the metrics would
    # replace the new result. The wrapper refuses before it removes either link.
    result_path = tmp_path / "result.json"
    metrics_path = tmp_path / "metrics.json"
    result_path.symlink_to(metrics_path)
    metrics_path.symlink_to(result_path)
    if resolve == "raises_like_3_11":
        _resolve_raising_on_loops(monkeypatch)

    def must_not_run(cmd: list[str], check: bool) -> SimpleNamespace:
        raise AssertionError("the benchmark command must not start")

    monkeypatch.setattr(collect_metrics.subprocess, "run", must_not_run)

    rc = collect_metrics.main(
        ["--result-json", str(result_path), "--metrics-json", str(metrics_path), "--", "true"]
    )

    assert rc == 2
    assert "same file as --result-json" in capsys.readouterr().err
    assert os.readlink(result_path) == str(metrics_path)
    assert os.readlink(metrics_path) == str(result_path)


@pytest.mark.parametrize("hops", [39, 40, 41, 60])
def test_long_link_chain_into_the_result_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    hops: int,
) -> None:
    # metrics.json reaches result.json through a chain of links, and result.json links back
    # to metrics.json, so resolve() and samefile() cannot tell. The walk compares every hop
    # with the result path and has no fixed hop limit, so a long chain is still refused.
    result_path = tmp_path / "result.json"
    metrics_path = tmp_path / "metrics.json"
    links = [tmp_path / f"link-{i}" for i in range(hops - 1)]
    chain = [metrics_path, *links, result_path]
    for here, there in zip(chain, chain[1:]):
        here.symlink_to(there)
    result_path.symlink_to(metrics_path)
    assert collect_metrics._link_chain_reaches(metrics_path, result_path)

    def must_not_run(cmd: list[str], check: bool) -> SimpleNamespace:
        raise AssertionError("the benchmark command must not start")

    monkeypatch.setattr(collect_metrics.subprocess, "run", must_not_run)

    rc = collect_metrics.main(
        ["--result-json", str(result_path), "--metrics-json", str(metrics_path), "--", "true"]
    )

    assert rc == 2
    assert "same file as --result-json" in capsys.readouterr().err
    assert result_path.is_symlink()


def test_default_metrics_path_stays_distinct_from_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result_path = tmp_path / "result.json"

    def fake_run(cmd: list[str], check: bool) -> SimpleNamespace:
        result_path.write_text('{"benchmarks": []}', encoding="utf-8")
        return SimpleNamespace(returncode=0)

    readings = iter([SimpleNamespace(ru_maxrss=0), SimpleNamespace(ru_maxrss=100)])
    monkeypatch.setattr(collect_metrics.resource, "getrusage", lambda who: next(readings))
    monkeypatch.setattr(collect_metrics.subprocess, "run", fake_run)
    monkeypatch.setattr(collect_metrics.sys, "platform", "linux")

    assert collect_metrics.main(["--result-json", str(result_path), "--", "true"]) == 0
    assert json.loads(result_path.read_text(encoding="utf-8")) == {"benchmarks": []}
    metrics = json.loads((tmp_path / "result.metrics.json").read_text(encoding="utf-8"))
    assert metrics["result_status"] == "ok"


def test_real_child_peak_matches_the_childs_own_reading(tmp_path: Path) -> None:
    """End to end on this host: one fresh wrapper, one child that reports its own maxrss."""
    if sys.platform not in collect_metrics.RU_MAXRSS_UNITS:
        pytest.skip(f"ru_maxrss unit unknown on {sys.platform}")
    child = tmp_path / "child.py"
    child.write_text(
        "import json, resource, sys\n"
        "block = bytearray(32 * 1024 * 1024)\n"
        "block[::4096] = b'x' * len(block[::4096])\n"
        "json.dump({'self': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},"
        " open(sys.argv[1], 'w'))\n",
        encoding="utf-8",
    )
    result = tmp_path / "result.json"
    metrics = tmp_path / "metrics.json"
    import subprocess

    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "collect_metrics.py"), "--result-json", str(result)]
        + ["--metrics-json", str(metrics), "--", sys.executable, str(child), str(result)],
        check=False,
    )
    payload = json.loads(metrics.read_text(encoding="utf-8"))
    memory = payload["metrics"]["memory"]
    _, divisor = collect_metrics.RU_MAXRSS_UNITS[sys.platform]

    child_own_kb = payload["result"]["self"] // divisor

    assert completed.returncode == 0
    # The child reads its own peak before it writes the result file and shuts down, and both
    # steps can raise the peak by a few hundred KiB. The wrapper sees the peak of the child's
    # whole life, so it may be slightly higher than the child's own reading, never lower. A
    # 1 MiB margin still catches a wrong unit (bytes vs KiB) or the wrapper's own process,
    # because the child holds a 32 MiB block that the wrapper never allocates.
    assert child_own_kb <= memory["child_peak_rss_kb"] <= child_own_kb + 1024
    assert memory["child_peak_rss_kb"] >= 32 * 1024


def test_unstartable_command_exits_2_and_replaces_old_metrics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = tmp_path / "r.json"
    metrics = tmp_path / "m.json"
    metrics.write_text('{"old": true}', encoding="utf-8")

    rc = collect_metrics.main(
        ["--result-json", str(result), "--metrics-json", str(metrics), "--", "no-such-cmd-161"]
    )

    err = capsys.readouterr().err
    assert rc == collect_metrics.EXIT_USAGE
    assert err.count("\n") == 1 and "no-such-cmd-161" in err and "Traceback" not in err
    payload = json.loads(metrics.read_text(encoding="utf-8"))
    assert payload["metrics"]["returncode"] is None
    assert payload["metrics"]["start_error"]
    assert "old" not in payload


def test_missing_command_exits_2_and_keeps_existing_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    result = tmp_path / "r.json"
    result.write_text("{}", encoding="utf-8")

    rc = collect_metrics.main(["--result-json", str(result), "--"])

    assert rc == collect_metrics.EXIT_USAGE
    assert "command is required" in capsys.readouterr().err
    assert result.exists()
