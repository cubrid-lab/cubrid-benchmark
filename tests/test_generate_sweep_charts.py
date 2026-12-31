"""The sweep figure must belong to the run it was drawn from."""

import importlib
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


def test_figure_names_its_run_and_stays_in_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The offline tests run without matplotlib and numpy, so both are replaced.
    matplotlib = MagicMock()
    figure = MagicMock()
    matplotlib.pyplot.subplots.return_value = (figure, [MagicMock() for _ in range(3)])
    monkeypatch.setitem(sys.modules, "matplotlib", matplotlib)
    monkeypatch.setitem(sys.modules, "matplotlib.pyplot", matplotlib.pyplot)
    monkeypatch.setitem(sys.modules, "numpy", MagicMock())
    monkeypatch.delitem(sys.modules, "scripts.generate_sweep_charts", raising=False)
    charts = importlib.import_module("scripts.generate_sweep_charts")
    monkeypatch.delitem(sys.modules, "scripts.generate_sweep_charts")

    phase = {"mean_ms": 1.0}
    sweep_path = tmp_path / "raw" / "sweep.json"
    sweep_path.parent.mkdir()
    sweep_path.write_text(
        json.dumps(
            {
                "metadata": {"pycubrid_version": "9.8.7", "iterations": 31},
                "sweep": {"100": {"execute": phase, "fetch": phase, "total": phase}},
            }
        )
    )
    monkeypatch.setattr(sys, "argv", ["generate_sweep_charts.py", str(sweep_path)])
    charts.main()

    title = figure.suptitle.call_args.args[0]
    assert "9.8.7" in title and "31 iterations" in title
    assert figure.savefig.call_args.args[0] == tmp_path / "figures" / "row_count_scaling.png"
