"""Shared regression evidence policy, issue drafting and filing (no network, no database)."""

from __future__ import annotations

import importlib
import io
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

compare_runs = cast(Any, importlib.import_module("compare_runs"))
run_provenance = cast(Any, importlib.import_module("run_provenance"))
evidence = cast(Any, importlib.import_module("regression_evidence"))
gap_to_issue = cast(Any, importlib.import_module("gap_to_issue"))
filer = cast(Any, importlib.import_module("file_regression_issue"))
nightly_compare = cast(Any, importlib.import_module("nightly_compare"))

BASE_OPS = {"insert": 100.0, "select": 200.0}


def _identity(**overrides: object) -> dict[str, object]:
    identity: dict[str, object] = {
        "host_class": "fixed:bench-01",
        "cpu": "cpu",
        "cores": 4,
        "os": "Ubuntu 24.04",
        "kernel": "6.8",
        "docker": "28.0.4",
        "cubrid_image": "cubrid/cubrid:11.4",
        "cubrid_image_digest": "sha256:abc",
        "cubrid_build": "11.4.6.1963",
        "python": "CPython 3.12.13",
        "scenario": "python-tier1",
        "workload_revision": "tier1-explicit-keys-v2",
        "schema": "s",
        "data_count": 10000,
        "transaction_policy": "t",
        "measurement_protocol": "m",
    }
    identity.update(overrides)
    return identity


def _run(
    root: Path,
    name: str,
    role: str,
    ops: dict[str, float],
    *,
    identity: dict[str, object] | None = None,
    pycubrid: str = "1.12.0",
    sha: str = "a" * 40,
    dirty: str | None = "false",
    extra_software: dict[str, object] | None = None,
    arm: str | None = None,
    date: str | None = None,
) -> Path:
    run_dir = root / name
    (run_dir / "raw").mkdir(parents=True)
    results = [{"name": k, "unit": "ops/sec", "value": v} for k, v in ops.items()]
    (run_dir / "raw" / "results.json").write_text(json.dumps(results), encoding="utf-8")
    text = run_provenance.render_run_yaml(
        run_id=name,
        date=date or f"2026-10-{len(name) % 28 + 1:02d}T00:00:00Z",
        label=name,
        role=role,
        identity=identity or _identity(),
        software={
            "benchmark_source_sha": sha,
            **({"benchmark_source_dirty": dirty} if dirty is not None else {}),
            **(extra_software or {}),
            "packages": {"pycubrid": pycubrid},
        },
        notes="",
        arm=arm,
        measurement={
            "command": f"pytest bench_pycubrid.py  # {name}",
            "artifact_url": "https://x/1",
        },
    )
    (run_dir / "run.yaml").write_text(text, encoding="utf-8")
    return run_dir


def _sides(
    tmp_path: Path,
    baseline_n: int,
    candidate_n: int,
    candidate_scale: float,
    *,
    jitter: float = 0.01,
    **candidate_kwargs: Any,
) -> tuple[list[Path], list[Path]]:
    baseline = [
        _run(
            tmp_path / "b",
            f"base-{i}",
            "baseline",
            {k: v * (1 + jitter * (i - 1)) for k, v in BASE_OPS.items()},
            pycubrid="1.11.0",
        )
        for i in range(baseline_n)
    ]
    candidate = [
        _run(
            tmp_path / "c",
            f"cand-{i}",
            "candidate",
            {k: v * candidate_scale * (1 + jitter * (i - 1)) for k, v in BASE_OPS.items()},
            **candidate_kwargs,
        )
        for i in range(candidate_n)
    ]
    return baseline, candidate


class TestTrialCounts:
    @pytest.mark.parametrize("trials", [0, 1, 2])
    def test_fewer_than_three_trials_is_insufficient(self, tmp_path: Path, trials: int) -> None:
        baseline, candidate = _sides(tmp_path, 3, trials, 0.80)

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "insufficient_evidence"
        assert report["eligible_for_issue"] is False
        assert report["exit_code"] == 0
        for operation in report["operations"]:
            assert operation["classification"].startswith("advisory:")

    def test_three_independent_trials_with_a_separated_12_percent_decline(
        self, tmp_path: Path
    ) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.88)

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "reproduced_regression"
        assert report["eligible_for_issue"] is True
        assert report["exit_code"] == 1
        assert report["independent_trials"] == {"baseline": 3, "candidate": 3}
        assert {op["classification"] for op in report["operations"]} == {"reproduced_regression"}

    @pytest.mark.parametrize("min_trials", [0, 1, 2])
    def test_the_three_trial_minimum_cannot_be_lowered(
        self, tmp_path: Path, min_trials: int
    ) -> None:
        # One or two trials per side with a separated decline would otherwise be reported as a
        # reproduced regression and made eligible for an issue.
        baseline, candidate = _sides(tmp_path, min_trials or 1, min_trials or 1, 0.80)

        with pytest.raises(ValueError, match="at least 3 independent trials"):
            evidence.evaluate(baseline, candidate, min_trials=min_trials)

    @pytest.mark.parametrize("min_trials", ["1", "2"])
    def test_cli_rejects_fewer_than_three_trials(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], min_trials: str
    ) -> None:
        baseline, candidate = _sides(tmp_path, 1, 1, 0.80)
        out = tmp_path / "evidence.json"
        argv = [arg for b in baseline for arg in ("--baseline-dir", str(b))]
        argv += [arg for c in candidate for arg in ("--candidate-dir", str(c))]

        assert evidence.main(argv + ["--min-trials", min_trials, "--output", str(out)]) == 2
        assert "--min-trials >= 3" in capsys.readouterr().err
        assert not out.exists()

    def test_a_stricter_minimum_still_applies(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.88)

        report = evidence.evaluate(baseline, candidate, min_trials=4)

        assert report["decision"] == "insufficient_evidence"
        assert report["eligible_for_issue"] is False
        assert report["thresholds"]["min_trials"] == 4

    def test_pedantic_rounds_and_copies_are_not_trials(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 1, 0.88)
        copy = tmp_path / "copy"
        copy.mkdir()
        (copy / "raw").mkdir()
        (copy / "raw" / "results.json").write_bytes(
            (candidate[0] / "raw" / "results.json").read_bytes()
        )
        (copy / "run.yaml").write_text(
            (candidate[0] / "run.yaml").read_text().replace("cand-0", "cand-copy"),
            encoding="utf-8",
        )

        report = evidence.evaluate(baseline, [candidate[0], candidate[0], copy])

        assert report["independent_trials"]["candidate"] == 1
        reasons = [run["reason"] for run in report["excluded_runs"]]
        assert any("repeats run_id" in reason for reason in reasons)
        assert any("identical raw results" in reason for reason in reasons)
        assert report["decision"] == "insufficient_evidence"


class TestBaselineArm:
    """Repeats of the baseline condition count as baseline trials (role vs comparison arm)."""

    def _experiment(self, root: Path, repeat_pycubrid: str = "1.11.0") -> list[Path]:
        runs = root / "runs"
        # Documented lifecycle: the first run of the group is role baseline, every later run is
        # role candidate. The two repeats measured the baseline condition (arm baseline).
        first = _run(
            runs,
            "2026-10-01_base",
            "baseline",
            BASE_OPS,
            pycubrid="1.11.0",
            date="2026-10-01T00:00:00Z",
        )
        repeats = [
            _run(
                runs,
                f"2026-10-0{i}_base-repeat",
                "candidate",
                {k: v * (1 + 0.01 * i) for k, v in BASE_OPS.items()},
                pycubrid=repeat_pycubrid,
                arm="baseline",
                date=f"2026-10-0{i}T00:00:00Z",
            )
            for i in (2, 3)
        ]
        return [first, *repeats]

    def _candidates(self, root: Path) -> list[Path]:
        return [
            _run(
                root / "cand",
                f"cand-{i}",
                "candidate",
                {k: v * 0.80 * (1 + 0.01 * i) for k, v in BASE_OPS.items()},
            )
            for i in range(3)
        ]

    def test_one_baseline_and_two_repeats_are_three_baseline_trials(self, tmp_path: Path) -> None:
        recorded = self._experiment(tmp_path / "exp")
        candidates = self._candidates(tmp_path)

        baselines, reason = run_provenance.select_baselines(candidates[0], [tmp_path / "exp"])
        report = evidence.evaluate(baselines, candidates)

        assert reason == "compatible baseline found"
        assert baselines == recorded
        assert report["independent_trials"] == {"baseline": 3, "candidate": 3}
        assert report["decision"] == "reproduced_regression"
        assert [t["arm"] for t in report["trials"]["baseline"]] == ["baseline"] * 3
        assert [t["role"] for t in report["trials"]["baseline"]] == [
            "baseline",
            "candidate",
            "candidate",
        ]

    def test_a_candidate_arm_run_is_never_a_baseline_trial(self, tmp_path: Path) -> None:
        exp = tmp_path / "exp"
        self._experiment(exp)
        stray_ops = {k: v * 1.07 for k, v in BASE_OPS.items()}  # distinct raw file, not a copy
        stray = _run(exp / "runs", "2026-10-09_after-fix", "candidate", stray_ops)
        candidates = self._candidates(tmp_path)

        baselines, _ = run_provenance.select_baselines(candidates[0], [exp])
        mixed = evidence.evaluate([*baselines, stray], candidates)

        assert stray not in baselines
        assert mixed["excluded_runs"] == []
        assert mixed["decision"] == "not_comparable"
        assert any("measured the 'candidate' arm" in r for r in mixed["reasons"])

    def test_a_baseline_arm_run_is_never_a_candidate(self, tmp_path: Path) -> None:
        recorded = self._experiment(tmp_path / "exp")
        candidates = self._candidates(tmp_path)

        report = evidence.evaluate(recorded[:1], [*candidates, recorded[1]])

        assert report["decision"] == "not_comparable"
        assert any("expected the 'candidate' arm" in r for r in report["reasons"])

    def test_repeats_with_other_software_are_still_rejected(self, tmp_path: Path) -> None:
        exp = tmp_path / "exp"
        self._experiment(exp, repeat_pycubrid="1.12.0")
        candidates = self._candidates(tmp_path)

        baselines, _ = run_provenance.select_baselines(candidates[0], [exp])
        report = evidence.evaluate(baselines, candidates)

        assert len(baselines) == 3
        assert report["decision"] == "not_comparable"
        assert "baseline trials mix software under test" in report["reasons"]

    def test_the_candidate_is_not_its_own_baseline(self, tmp_path: Path) -> None:
        exp = tmp_path / "exp"
        recorded = self._experiment(exp)

        baselines, _ = run_provenance.select_baselines(recorded[-1], [exp])

        assert baselines == recorded[:-1]

    @pytest.mark.parametrize(
        ("role", "arm", "message"),
        [
            ("baseline", "candidate", "role 'baseline' but arm 'candidate'"),
            ("candidate", "control", "arm 'control'"),
            # A valid arm never makes up for a missing or unknown lifecycle role.
            ("", "baseline", "baseline run has role {}, expected"),
            ("control", "baseline", "baseline run has role 'control', expected"),
        ],
    )
    def test_invalid_role_and_arm_pairs_are_not_comparable(
        self, tmp_path: Path, role: str, arm: str, message: str
    ) -> None:
        bad = _run(tmp_path / "b", "bad", role, BASE_OPS, arm=arm)
        candidates = self._candidates(tmp_path)

        report = evidence.evaluate([bad], candidates)

        assert report["decision"] == "not_comparable"
        assert any(message in r for r in report["reasons"])
        # Nor is such a run ever selected as baseline evidence.
        exp = tmp_path / "exp" / "runs"
        exp.mkdir(parents=True)
        (bad.parent / bad.name).rename(exp / bad.name)
        baselines, _ = run_provenance.select_baselines(candidates[0], [tmp_path / "exp"])
        assert baselines == []

    @pytest.mark.parametrize("value", ["null", '""', ""])
    def test_an_explicit_null_or_empty_arm_is_not_the_role(
        self, tmp_path: Path, value: str
    ) -> None:
        # Only an absent arm key falls back to the role; a present but empty arm is malformed.
        run = _run(tmp_path / "exp" / "runs", "2026-10-01_bad", "baseline", BASE_OPS)
        text = (run / "run.yaml").read_text(encoding="utf-8")
        lines = [
            f"arm: {value}".rstrip() if ln.startswith("arm:") else ln for ln in text.splitlines()
        ]
        (run / "run.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        candidates = self._candidates(tmp_path)

        report = evidence.evaluate([run], candidates)
        baselines, _ = run_provenance.select_baselines(candidates[0], [tmp_path / "exp"])

        assert report["decision"] == "not_comparable"
        assert any("baseline run has arm" in r for r in report["reasons"])
        assert baselines == []

    def test_stored_runs_without_arm_keep_their_role(self, tmp_path: Path) -> None:
        legacy = _run(tmp_path / "exp" / "runs", "2026-10-01_old", "baseline", BASE_OPS)
        text = (legacy / "run.yaml").read_text(encoding="utf-8")
        (legacy / "run.yaml").write_text(
            "\n".join(line for line in text.splitlines() if not line.startswith("arm:")) + "\n",
            encoding="utf-8",
        )
        candidates = self._candidates(tmp_path)

        baselines, _ = run_provenance.select_baselines(candidates[0], [tmp_path / "exp"])

        assert baselines == [legacy]
        assert compare_runs._load_run(legacy)["arm"] == "baseline"


class TestDecisions:
    def test_noisy_8_percent_change_is_investigate_not_an_issue(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.92, jitter=0.05)

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "investigate"
        assert report["eligible_for_issue"] is False

    def test_overlapping_12_percent_decline_is_investigate(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.88, jitter=0.15)

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "investigate"
        assert not any(op["ranges_separated"] for op in report["operations"])

    def test_within_noise_band_is_equivalent(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.98)

        assert evidence.evaluate(baseline, candidate)["decision"] == "equivalent"

    def test_wrong_comparable_group_is_not_comparable(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(
            tmp_path, 3, 3, 0.80, identity=_identity(host_class="fixed:other")
        )

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "not_comparable"
        assert report["exit_code"] == 3
        assert any("host_class differs" in reason for reason in report["reasons"])

    def test_different_workload_is_not_comparable(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(
            tmp_path, 3, 3, 0.80, identity=_identity(workload_revision="tier1-other")
        )

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "not_comparable"

    @pytest.mark.parametrize(
        ("kwargs", "message"),
        [
            ({"sha": "unknown"}, "no pinned benchmark_source_sha"),
            ({"sha": "abc"}, "full Git object ID"),
            ({"dirty": "true"}, "not from a verified clean source tree"),
            ({"dirty": None}, "not from a verified clean source tree"),
            ({"dirty": "unknown"}, "not from a verified clean source tree"),
        ],
    )
    def test_unpinned_source_is_not_comparable(
        self, tmp_path: Path, kwargs: dict[str, Any], message: str
    ) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.80, **kwargs)

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "not_comparable"
        assert any(message in reason for reason in report["reasons"])

    def test_mixed_candidate_software_is_not_comparable(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 2, 0.80)
        candidate.append(_run(tmp_path / "c", "cand-x", "candidate", BASE_OPS, pycubrid="1.13.0"))

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "not_comparable"
        assert any("mix software" in reason for reason in report["reasons"])

    @pytest.mark.parametrize("damage", ["missing", "corrupt", "no-run-yaml"])
    def test_missing_or_corrupt_raw_results_are_errors(self, tmp_path: Path, damage: str) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.80)
        if damage == "missing":
            (candidate[1] / "raw" / "results.json").unlink()
        elif damage == "corrupt":
            (candidate[1] / "raw" / "results.json").write_text("{not json", encoding="utf-8")
        else:
            (candidate[1] / "run.yaml").unlink()

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "error"
        assert report["exit_code"] == 2
        assert report["eligible_for_issue"] is False

    def test_dedup_key_ignores_per_run_fields(self, tmp_path: Path) -> None:
        first = evidence.evaluate(*_sides(tmp_path / "1", 3, 3, 0.88))
        rerun = evidence.evaluate(
            *_sides(
                tmp_path / "2",
                3,
                3,
                0.88,
                extra_software={"github_run": "https://x/runs/99", "verified_versions_file": "v"},
            )
        )

        assert rerun["decision"] == "reproduced_regression"
        assert first["dedup_key"] == rerun["dedup_key"]

    @pytest.mark.parametrize("scale", [0.0, -1.0])
    def test_non_positive_throughput_is_an_error(self, tmp_path: Path, scale: float) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, scale)

        report = evidence.evaluate(baseline, candidate)

        assert report["decision"] == "error"
        assert report["eligible_for_issue"] is False
        assert any("non-finite or non-positive" in reason for reason in report["reasons"])

    def test_cli_exit_codes_and_report(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.88)
        out = tmp_path / "evidence.json"
        argv = [arg for b in baseline for arg in ("--baseline-dir", str(b))]
        argv += [arg for c in candidate for arg in ("--candidate-dir", str(c))]

        assert evidence.main(argv + ["--output", str(out)]) == 1
        assert json.loads(out.read_text())["schema"] == evidence.SCHEMA


class TestDraftsAgreeWithEvidence:
    def _report(self, tmp_path: Path, scale: float, candidates: int = 3) -> dict[str, Any]:
        baseline, candidate = _sides(tmp_path, 3, candidates, scale)
        return evidence.evaluate(baseline, candidate)

    def test_reproduced_regression_draft_names_every_run(self, tmp_path: Path) -> None:
        report = self._report(tmp_path, 0.88)

        selected = gap_to_issue._select_operations(report, 10.0, 3)
        title, body = gap_to_issue._render_issue(report, selected[0], "e.json", "x/y")

        assert len(selected) == 2
        assert "reproduced regression" in title and "aaaaaaaaaaaa" in title
        for run in ("base-0", "base-1", "base-2", "cand-0", "cand-1", "cand-2"):
            assert f"`{run}`" in body
        assert "raw/results.json" in body
        assert "pytest bench_pycubrid.py  # cand-2" in body
        assert "https://x/1" in body
        assert "explicit approval" in body
        assert report["dedup_key"] in body

    @pytest.mark.parametrize(("scale", "candidates"), [(0.88, 2), (0.92, 3), (0.98, 3)])
    def test_no_draft_without_eligible_evidence(
        self, tmp_path: Path, scale: float, candidates: int
    ) -> None:
        report = self._report(tmp_path, scale, candidates)

        assert gap_to_issue._select_operations(report, 10.0, 3) == []

    @pytest.mark.parametrize("min_replications", [1, 2])
    def test_issue_drafting_cannot_lower_the_trial_minimum(
        self, tmp_path: Path, min_replications: int
    ) -> None:
        report = self._report(tmp_path, 0.88)

        with pytest.raises(ValueError, match="at least 3 independent trials"):
            gap_to_issue._select_operations(report, 10.0, min_replications)

    @pytest.mark.parametrize("min_replications", ["1", "2"])
    def test_drafting_cli_rejects_fewer_than_three_replications(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], min_replications: str
    ) -> None:
        report_path = tmp_path / "evidence.json"
        report_path.write_text(json.dumps(self._report(tmp_path, 0.88)), encoding="utf-8")
        out = tmp_path / "drafts"
        argv = ["--report", str(report_path), "--min-replications", min_replications]

        assert gap_to_issue.main(argv + ["--output-dir", str(out)]) == gap_to_issue.EXIT_ERROR
        assert "at least 3 independent trials" in capsys.readouterr().err
        assert not out.exists()

    @pytest.mark.parametrize("text", ["[]", "null", '"report"', "7"])
    @pytest.mark.parametrize("source", ["file", "stdin"])
    def test_non_object_report_exits_2_with_one_line(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        text: str,
        source: str,
    ) -> None:
        out = tmp_path / "drafts"
        if source == "file":
            report_path = tmp_path / "evidence.json"
            report_path.write_text(text, encoding="utf-8")
            argv = ["--report", str(report_path)]
        else:
            monkeypatch.setattr(sys, "stdin", io.StringIO(text))
            argv = []

        assert gap_to_issue.main(argv + ["--output-dir", str(out)]) == gap_to_issue.EXIT_ERROR
        err = capsys.readouterr().err
        assert err.count("\n") == 1 and "expected a JSON object" in err
        assert not out.exists()

    def test_filing_rejects_a_non_object_report(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        evidence = tmp_path / "evidence.json"
        evidence.write_text("[]", encoding="utf-8")

        assert filer.main(["--evidence", str(evidence)]) == 2
        assert "expected a JSON object" in capsys.readouterr().err

    def test_issue_drafting_honours_a_stricter_minimum(self, tmp_path: Path) -> None:
        report = self._report(tmp_path, 0.88)

        assert gap_to_issue._select_operations(report, 10.0, 4) == []

    def test_plain_compare_report_is_never_issue_evidence(self) -> None:
        compare_report = {
            "summary": {"replications": 5, "overall_status": "fail"},
            "operations": [{"name": "op", "status": "fail", "percent_change": -20.0}],
        }

        assert gap_to_issue._select_operations(compare_report, 10.0, 3) == []

    def test_nightly_evidence_uses_the_caller_thresholds(self, tmp_path: Path) -> None:
        experiment = tmp_path / "experiment"
        for i in range(3):
            _run(experiment / "runs", f"base-{i}", "baseline", BASE_OPS, pycubrid="1.11.0")
        candidate = _run(tmp_path, "cand", "candidate", {k: v * 0.94 for k, v in BASE_OPS.items()})

        report = nightly_compare.decide(candidate, [experiment], 8.0, 12.0)

        assert report["summary"]["overall_status"] == "pass"
        assert report["evidence"]["thresholds"]["noise_percent"] == 8.0
        assert {op["classification"] for op in report["evidence"]["operations"]} == {
            "advisory:equivalent"
        }

    def test_nightly_single_candidate_never_opens_an_issue(self, tmp_path: Path) -> None:
        experiment = tmp_path / "experiment"
        for i in range(3):
            _run(experiment / "runs", f"base-{i}", "baseline", BASE_OPS, pycubrid="1.11.0")
        candidate = _run(tmp_path, "cand", "candidate", {k: v * 0.5 for k, v in BASE_OPS.items()})
        output = tmp_path / "gh"

        rc = nightly_compare.main(
            ["--candidate-dir", str(candidate), "--search", str(experiment)]
            + ["--output-dir", str(tmp_path / "out"), "--github-output", str(output)]
        )

        values = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert rc == 0
        assert values["status"] == "fail"  # the comparator still reports the threshold alert
        assert values["evidence"] == "insufficient_evidence"
        assert values["open_issue"] == "false"


def _forbidden(*args: object, **kwargs: object) -> Any:
    raise AssertionError("a test tried to run a real command")


class FakeGh:
    def __init__(self, existing: str = "", fail_on: str | None = None) -> None:
        self.calls: list[list[str]] = []
        self.existing = existing
        self.fail_on = fail_on

    def __call__(self, command: Sequence[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(command))
        verb = command[2]
        if verb == self.fail_on:
            return subprocess.CompletedProcess(command, 1, "", "HTTP 403: Resource not accessible")
        output = self.existing if verb == "list" else "https://github.com/x/y/issues/9\n"
        return subprocess.CompletedProcess(command, 0, output, "")


class TestFiling:
    REPO = "cubrid-lab/cubrid-benchmark"

    def _eligible(self, tmp_path: Path) -> dict[str, Any]:
        baseline, candidate = _sides(tmp_path, 3, 3, 0.88)
        return evidence.evaluate(baseline, candidate)

    @pytest.fixture(autouse=True)
    def _repo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
        # Never reach the real gh CLI from a test.
        monkeypatch.setattr(filer, "_run", _forbidden)
        monkeypatch.setattr(filer.subprocess, "run", _forbidden)

    def test_plan_only_by_default(self, tmp_path: Path) -> None:
        gh = FakeGh()

        outcome = filer.file_issue(self._eligible(tmp_path), self.REPO, execute=False, runner=gh)

        assert outcome["action"] == "plan"
        assert gh.calls == []

    def test_running_in_another_repository_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GITHUB_REPOSITORY", "cubrid-lab/pycubrid")
        gh = FakeGh()

        outcome = filer.file_issue(self._eligible(tmp_path), self.REPO, execute=True, runner=gh)
        other = filer.file_issue(
            self._eligible(tmp_path / "o"), "cubrid-lab/pycubrid", execute=True, runner=gh
        )

        assert outcome["action"] == "refused" and other["action"] == "refused"
        assert gh.calls == []

    def test_cross_repository_filing_is_refused(self, tmp_path: Path) -> None:
        gh = FakeGh()

        outcome = filer.file_issue(
            self._eligible(tmp_path), "cubrid-lab/pycubrid", execute=True, runner=gh
        )

        assert outcome["action"] == "refused"
        assert gh.calls == []

    def test_creates_one_issue_when_none_matches(self, tmp_path: Path) -> None:
        gh = FakeGh()

        outcome = filer.file_issue(self._eligible(tmp_path), self.REPO, execute=True, runner=gh)

        assert outcome["action"] == "created"
        assert [call[2] for call in gh.calls] == ["list", "create"]
        assert any(outcome["dedup_key"] in part for part in gh.calls[0])

    def test_comments_on_the_matching_issue_instead_of_a_new_one(self, tmp_path: Path) -> None:
        gh = FakeGh(existing="42\n")

        outcome = filer.file_issue(self._eligible(tmp_path), self.REPO, execute=True, runner=gh)

        assert outcome == {**outcome, "action": "commented", "number": "42"}
        assert [call[2] for call in gh.calls] == ["list", "comment"]

    def test_permission_failure_is_an_error_not_a_filed_issue(self, tmp_path: Path) -> None:
        gh = FakeGh(fail_on="create")

        with pytest.raises(filer.FilingError, match="403"):
            filer.file_issue(self._eligible(tmp_path), self.REPO, execute=True, runner=gh)

    def test_ineligible_evidence_files_nothing(self, tmp_path: Path) -> None:
        baseline, candidate = _sides(tmp_path, 3, 1, 0.5)
        gh = FakeGh()

        outcome = filer.file_issue(
            evidence.evaluate(baseline, candidate), self.REPO, execute=True, runner=gh
        )

        assert outcome["action"] == "none"
        assert gh.calls == []

    def test_cli_permission_failure_exit_code(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = tmp_path / "evidence.json"
        path.write_text(json.dumps(self._eligible(tmp_path)), encoding="utf-8")
        gh = FakeGh(fail_on="list")
        monkeypatch.setattr(filer, "_run", gh)

        assert filer.main(["--evidence", str(path), "--execute"]) == 2
        assert [call[2] for call in gh.calls] == ["list"]

    def test_default_runner_is_resolved_at_call_time(self, tmp_path: Path) -> None:
        # Regression: a default argument once bound the real gh runner past the test's mock.
        with pytest.raises(AssertionError, match="real command"):
            filer.file_issue(self._eligible(tmp_path), self.REPO, execute=True)
