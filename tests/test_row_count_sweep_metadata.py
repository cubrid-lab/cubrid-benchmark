"""Offline tests for row-count sweep metadata discovery.

These tests verify that the script correctly captures the actual pycubrid
and Python interpreter versions without opening a database connection.
"""

import json

# Import the functions we're testing
import sys
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from row_count_sweep import _get_pycubrid_version, _get_python_version


class TestPycubridVersionDiscovery:
    """Test that pycubrid version is correctly discovered at runtime."""

    def test_get_pycubrid_version_with_valid_version(self):
        """When pycubrid has a __version__ attribute, return it."""
        with patch("row_count_sweep.pycubrid") as mock_pycubrid:
            mock_pycubrid.__version__ = "0.5.0+abc123"
            assert _get_pycubrid_version() == "0.5.0+abc123"

    def test_get_pycubrid_version_missing_attribute(self):
        """When pycubrid lacks __version__, return 'unknown'."""
        with patch("row_count_sweep.pycubrid") as mock_pycubrid:
            del mock_pycubrid.__version__
            assert _get_pycubrid_version() == "unknown"

    def test_get_pycubrid_version_exception(self):
        """When accessing __version__ raises an exception, return 'unknown'."""
        with patch("row_count_sweep.pycubrid") as mock_pycubrid:
            type(mock_pycubrid).__version__ = PropertyMock(
                side_effect=RuntimeError("version unavailable")
            )
            assert _get_pycubrid_version() == "unknown"


class TestPythonVersionDiscovery:
    """Test that Python interpreter version is correctly discovered."""

    def test_get_python_version_format(self):
        """Python version should be in the format 'Implementation Version'."""
        result = _get_python_version()
        parts = result.split(" ")
        assert len(parts) == 2, f"Expected 'Implementation Version', got '{result}'"
        impl, version = parts
        # Implementation is typically CPython, PyPy, Jython, etc.
        assert impl in ("CPython", "PyPy", "Jython", "IronPython")
        # Version is X.Y.Z
        version_parts = version.split(".")
        assert len(version_parts) >= 2

    def test_get_python_version_contains_implementation(self):
        """Python version should start with the implementation name."""
        with patch(
            "row_count_sweep.platform.python_implementation",
            return_value="CPython",
        ):
            with patch("row_count_sweep.platform.python_version", return_value="3.12.8"):
                result = _get_python_version()
                assert result == "CPython 3.12.8"

    def test_get_python_version_contains_version(self):
        """Python version should include the semantic version."""
        result = _get_python_version()
        # Should contain at least major.minor.patch pattern
        assert any(c.isdigit() for c in result)
        assert "." in result


class TestMetadataIntegration:
    """Test that metadata is correctly written to the output JSON."""

    def test_metadata_includes_actual_versions(self, tmp_path):
        """Verify that metadata fields contain discovered versions, not hardcoded values."""
        # This is an offline test; we stub the connection and measurement functions
        with patch("row_count_sweep.Connection") as mock_conn_class:
            with patch("row_count_sweep.setup_table"):
                with patch("row_count_sweep.bench_select_fetch") as mock_bench:
                    with patch("row_count_sweep.teardown_table"):
                        with patch(
                            "row_count_sweep._get_pycubrid_version", return_value="0.5.5+test"
                        ):
                            with patch(
                                "row_count_sweep._get_python_version", return_value="CPython 3.14.0"
                            ):
                                # Mock the connection and bench result
                                mock_conn = MagicMock()
                                mock_conn_class.return_value = mock_conn
                                mock_bench.return_value = {
                                    "execute": {"mean_ms": 1.0, "count": 10},
                                    "fetch": {"mean_ms": 2.0, "count": 10},
                                    "total": {"mean_ms": 3.0, "count": 10},
                                }

                                # Run main with mocked args
                                import sys

                                old_argv = sys.argv
                                try:
                                    sys.argv = [
                                        "row_count_sweep.py",
                                        "--max-rows",
                                        "100",
                                        "--iterations",
                                        "5",
                                        "--warmup",
                                        "1",
                                        "--output",
                                        str(tmp_path / "test_output.json"),
                                    ]

                                    # Import and call main
                                    from row_count_sweep import main

                                    main()

                                    # Read and verify the output
                                    output_file = tmp_path / "test_output.json"
                                    assert output_file.exists()
                                    with open(output_file) as f:
                                        results = json.load(f)

                                    # Verify metadata contains the discovered versions
                                    assert results["metadata"]["pycubrid_version"] == "0.5.5+test"
                                    assert results["metadata"]["python_version"] == "CPython 3.14.0"
                                    # Verify they are not hardcoded old values
                                    assert (
                                        results["metadata"]["pycubrid_version"] != "0.5.0+16a8634"
                                    )
                                    assert results["metadata"]["python_version"] != "CPython 3.12.8"

                                finally:
                                    sys.argv = old_argv

    def test_metadata_json_includes_discovered_versions(self, tmp_path):
        """Verify JSON output contains discovered versions, not hardcoded.

        Issue #100: Verify that metadata fields contain discovered versions
        from runtime detection, not hardcoded values.
        """
        with patch("row_count_sweep.Connection") as mock_conn_class:
            with patch("row_count_sweep.setup_table"):
                with patch(
                    "row_count_sweep.bench_select_fetch",
                    return_value={
                        "execute": {"mean_ms": 1.0, "count": 10},
                        "fetch": {"mean_ms": 2.0, "count": 10},
                        "total": {"mean_ms": 3.0, "count": 10},
                    },
                ):
                    with patch("row_count_sweep.teardown_table"):
                        with patch(
                            "row_count_sweep._get_pycubrid_version",
                            return_value="unknown",
                        ):
                            with patch(
                                "row_count_sweep._get_python_version",
                                return_value="PyPy 3.10.0",
                            ):
                                mock_conn = MagicMock()
                                mock_conn_class.return_value = mock_conn

                                import sys

                                old_argv = sys.argv
                                try:
                                    sys.argv = [
                                        "row_count_sweep.py",
                                        "--max-rows",
                                        "100",
                                        "--iterations",
                                        "5",
                                        "--warmup",
                                        "1",
                                        "--output",
                                        str(tmp_path / "test_unknown.json"),
                                    ]

                                    from row_count_sweep import main

                                    main()

                                    output_file = tmp_path / "test_unknown.json"
                                    assert output_file.exists()
                                    with open(output_file) as f:
                                        results = json.load(f)

                                    # Verify discovered versions are used
                                    assert results["metadata"]["pycubrid_version"] == "unknown"
                                    assert "PyPy" in results["metadata"]["python_version"]
                                    assert "3.10.0" in results["metadata"]["python_version"]

                                finally:
                                    sys.argv = old_argv


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
