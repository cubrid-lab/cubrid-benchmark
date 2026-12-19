"""Offline tests for exception-safe resource cleanup in row-count sweep.

These tests verify that the script closes cursors and connections even
when setup, measurement, or teardown fails. Failures during cleanup are
reported but do not suppress the original error.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch, call

import pytest

# Import the functions we're testing
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
from row_count_sweep import setup_table, teardown_table, bench_select_fetch


class TestSetupTableExceptionSafety:
    """Test that setup_table closes cursors even on failure."""

    def test_setup_table_closes_cursor_on_insert_failure(self):
        """When INSERT fails, cursor is still closed."""
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value = cur

        # Fail on the INSERT statement
        cur.execute.side_effect = [None, None, RuntimeError("insert failed")]

        with pytest.raises(RuntimeError, match="insert failed"):
            setup_table(conn, 10)

        # Verify cursor.close() was called
        cur.close.assert_called_once()

    def test_setup_table_closes_cursor_on_commit_failure(self):
        """When commit fails during insert, cursor is still closed."""
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value = cur
        conn.commit.side_effect = [None, RuntimeError("commit failed")]

        with pytest.raises(RuntimeError, match="commit failed"):
            setup_table(conn, 2)

        # Cursor must be closed even though commit failed
        cur.close.assert_called_once()


class TestTeardownTableExceptionSafety:
    """Test that teardown_table closes cursors even on failure."""

    def test_teardown_closes_cursor_on_drop_failure(self):
        """When DROP TABLE fails, cursor is still closed."""
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value = cur
        cur.execute.side_effect = RuntimeError("drop failed")

        with pytest.raises(RuntimeError, match="drop failed"):
            teardown_table(conn)

        cur.close.assert_called_once()

    def test_teardown_closes_cursor_on_commit_failure(self):
        """When commit fails after DROP, cursor is still closed."""
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value = cur
        conn.commit.side_effect = RuntimeError("commit failed")

        with pytest.raises(RuntimeError, match="commit failed"):
            teardown_table(conn)

        cur.close.assert_called_once()


class TestBenchSelectFetchExceptionSafety:
    """Test that bench_select_fetch closes cursors even on failure."""

    def test_bench_closes_cursor_on_execute_failure(self):
        """When execute fails, cursor is still closed."""
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value = cur
        cur.execute.side_effect = RuntimeError("execute failed")

        with pytest.raises(RuntimeError, match="execute failed"):
            bench_select_fetch(conn, 100, 1, 0)

        # Cursor must be closed even though execute failed
        cur.close.assert_called()

    def test_bench_closes_cursor_on_fetchall_failure(self):
        """When fetchall fails, cursor is still closed."""
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value = cur
        cur.fetchall.side_effect = RuntimeError("fetch failed")

        with pytest.raises(RuntimeError, match="fetch failed"):
            bench_select_fetch(conn, 100, 1, 0)

        cur.close.assert_called()

    def test_bench_closes_cursor_on_assertion_failure(self):
        """When row count assertion fails, cursor is still closed."""
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value = cur
        cur.fetchall.return_value = []  # Empty; will fail assertion

        with pytest.raises(AssertionError, match="Expected 100 rows"):
            bench_select_fetch(conn, 100, 1, 0)

        cur.close.assert_called()


class TestMainExceptionSafety:
    """Test that main() cleans up even on measurement failures."""

    def test_main_closes_connection_on_setup_failure(self):
        """When setup fails, connection is still closed."""
        with patch("row_count_sweep.Connection") as mock_conn_class:
            with patch("row_count_sweep.setup_table") as mock_setup:
                mock_conn = MagicMock()
                mock_conn_class.return_value = mock_conn
                mock_setup.side_effect = RuntimeError("setup failed")

                with patch("sys.argv", ["row_count_sweep.py", "--max-rows", "100"]):
                    with pytest.raises(RuntimeError, match="setup failed"):
                        from row_count_sweep import main
                        main()

                # Connection must be closed despite setup failure
                mock_conn.close.assert_called_once()

    def test_main_calls_teardown_before_close(self):
        """When bench fails, teardown is called before close."""
        with patch("row_count_sweep.Connection") as mock_conn_class:
            with patch("row_count_sweep.setup_table"):
                with patch("row_count_sweep.bench_select_fetch") as mock_bench:
                    with patch("row_count_sweep.teardown_table") as mock_teardown:
                        mock_conn = MagicMock()
                        mock_conn_class.return_value = mock_conn
                        mock_bench.side_effect = RuntimeError("bench failed")

                        with patch("sys.argv", ["row_count_sweep.py", "--max-rows", "100"]):
                            with pytest.raises(RuntimeError, match="bench failed"):
                                from row_count_sweep import main
                                main()

                        # Verify both cleanup functions were called
                        mock_teardown.assert_called_once()
                        mock_conn.close.assert_called_once()

    def test_main_preserves_original_error_when_cleanup_also_fails(self):
        """When bench fails AND cleanup fails, original error is raised."""
        with patch("row_count_sweep.Connection") as mock_conn_class:
            with patch("row_count_sweep.setup_table"):
                with patch("row_count_sweep.bench_select_fetch") as mock_bench:
                    with patch("row_count_sweep.teardown_table") as mock_teardown:
                        mock_conn = MagicMock()
                        mock_conn_class.return_value = mock_conn
                        mock_bench.side_effect = RuntimeError("original error")
                        mock_teardown.side_effect = RuntimeError("cleanup error")

                        with patch("sys.argv", ["row_count_sweep.py", "--max-rows", "100"]):
                            with pytest.raises(RuntimeError, match="original error"):
                                from row_count_sweep import main
                                main()

                        # Both happened, but original error is raised
                        mock_teardown.assert_called_once()
                        mock_conn.close.assert_called_once()


class TestCleanupNotCalledWhenTableNotCreated:
    """Test that teardown is NOT called if setup never completed."""

    def test_no_teardown_if_connection_fails(self):
        """If Connection() fails, teardown is never called."""
        with patch("row_count_sweep.Connection") as mock_conn_class:
            with patch("row_count_sweep.teardown_table") as mock_teardown:
                mock_conn_class.side_effect = RuntimeError("connection failed")

                with patch("sys.argv", ["row_count_sweep.py", "--max-rows", "100"]):
                    with pytest.raises(RuntimeError, match="connection failed"):
                        from row_count_sweep import main
                        main()

                # teardown should NOT be called
                mock_teardown.assert_not_called()

    def test_no_teardown_if_setup_never_completed(self):
        """If setup() raises, bench_sweep_created stays False."""
        with patch("row_count_sweep.Connection") as mock_conn_class:
            with patch("row_count_sweep.setup_table") as mock_setup:
                with patch("row_count_sweep.teardown_table") as mock_teardown:
                    mock_conn = MagicMock()
                    mock_conn_class.return_value = mock_conn
                    mock_setup.side_effect = RuntimeError("setup failed")

                    with patch("sys.argv", ["row_count_sweep.py", "--max-rows", "100"]):
                        with pytest.raises(RuntimeError, match="setup failed"):
                            from row_count_sweep import main
                            main()

                    # teardown should NOT be called if setup never completed
                    mock_teardown.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
