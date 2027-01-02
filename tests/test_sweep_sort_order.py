from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def test_shuffled_sweep_keys_sort_numerically(tmp_path: Path, monkeypatch) -> None:
    try:
        import generate_sweep_charts as mod
    except ImportError:
        import pytest
        pytest.skip("matplotlib/numpy not installed in this environment")

    run_dir = tmp_path / "run"
    raw_dir = run_dir / "raw"
    raw_dir.mkdir(parents=True)
    sweep_path = raw_dir / "sweep.json"
    sweep_path.write_text(
        json.dumps({
            "metadata": {"pycubrid_version": "1.0.0", "iterations": 3},
            "sweep": {
                "100": {"execute": {"mean_ms": 2.0}, "fetch": {"mean_ms": 3.0}, "total": {"mean_ms": 5.0}},
                "10": {"execute": {"mean_ms": 1.0}, "fetch": {"mean_ms": 1.0}, "total": {"mean_ms": 2.0}},
                "1000": {"execute": {"mean_ms": 4.0}, "fetch": {"mean_ms": 6.0}, "total": {"mean_ms": 10.0}},
            },
        }),
        encoding="utf-8",
    )
    captured = {}
    orig_plot = mod.plt.Axes.plot

    def spy_plot(self, x, y, *args, **kwargs):
        if kwargs.get("label") == "Total":
            captured["x"] = list(x)
            captured["y"] = list(y)
        return orig_plot(self, x, y, *args, **kwargs)

    monkeypatch.setattr(mod.plt.Axes, "plot", spy_plot)
    monkeypatch.setattr(sys, "argv", ["generate_sweep_charts.py", str(sweep_path)])
    mod.main()
    assert captured["x"] == [10, 100, 1000]
    assert captured["y"] == [2.0, 5.0, 10.0]
