from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from summarize_prepared_batch import summarise_semantics  # noqa: E402


def test_summarise_semantics_reports_added_missing_and_null(tmp_path: Path) -> None:
    (tmp_path / "semantics_11.4.json").write_text(
        json.dumps({
            "meta": {"server_version": "11.4"},
            "results": {
                "insert": {
                    "same": {"ok": True},
                    "removed": {"ok": True},
                    "null_vs_missing": None,
                }
            },
        }),
        encoding="utf-8",
    )
    (tmp_path / "semantics_11.2.json").write_text(
        json.dumps({
            "meta": {"server_version": "11.2"},
            "results": {
                "insert": {
                    "same": {"ok": True},
                    "added_scenario": {"ok": False},
                },
                "extra_path": {
                    "explicit_null": None,
                },
            },
        }),
        encoding="utf-8",
    )
    summary = summarise_semantics(str(tmp_path))
    diffs = {(d["path"], d["scenario"]): d["status"] for d in summary["differences_ignoring_message_text"]}
    assert diffs == {
        ("insert", "added_scenario"): "added",
        ("insert", "removed"): "missing",
        ("insert", "null_vs_missing"): "missing",
        ("extra_path", "explicit_null"): "added",
    }
