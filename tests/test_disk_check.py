"""
tests/test_disk_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 2 Tests — Disk Nearly Full + RCA

We use a MockMonitoringClient (same pattern as Phase 1) to inject fixed
disk % values so tests are deterministic regardless of actual disk state.

For the filesystem scan tests, we use Python's tmp_path fixture (pytest)
to create real temp directories with known file sizes.

Run: pytest tests/test_disk_check.py -v
"""

import os
import sys
import pytest
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checks.disk_check import (
    run_check,
    get_top_large_items,
    get_disk_summary,
    get_disk_path,
    _bytes_to_human,
    _categorize_file,
    DEFAULT_DISK_THRESHOLD_WARNING,
    DEFAULT_DISK_THRESHOLD_CRITICAL,
)
from checks.base import Status
from rca.disk_rca import analyze


# ─── Mock Monitoring Client ────────────────────────────────────────────────────

class MockMonitoringClient:
    """Fake monitoring client that returns a fixed disk usage %."""

    def __init__(self, disk_percent: float):
        self.disk_percent = disk_percent

    def get_disk_usage(self, path: str = "/") -> dict:
        return {
            "metric": {
                "type": "agent.googleapis.com/disk/percent_used",
                "labels": {"instance_name": "web-server-01"}
            },
            "resource": {"type": "gce_instance"},
            "points": [
                {
                    "interval": {"start_time": "2024-01-15T09:00:00Z"},
                    "value": {"double_value": self.disk_percent, "unit": "percent"}
                }
            ]
        }


# ─── Test: Result Shape ────────────────────────────────────────────────────────

class TestDiskCheckResultShape:
    """Verify the check always returns a properly shaped result dict."""

    def _run(self, pct=50.0):
        # Pass a specific path to avoid scanning the entire C: drive if it ever exceeded threshold
        return run_check(client=MockMonitoringClient(pct), path="tests")

    def test_result_has_required_keys(self):
        result = self._run()
        required = [
            "check_name", "status", "value", "unit",
            "diagnosis", "recommendation", "details",
            "metric_type", "timestamp", "passed"
        ]
        for key in required:
            assert key in result, f"Missing key: {key}"

    def test_check_name_is_correct(self):
        assert self._run()["check_name"] == "Disk Nearly Full"

    def test_unit_is_percent(self):
        assert self._run()["unit"] == "percent"

    def test_metric_type_is_gcp_format(self):
        assert "googleapis.com" in self._run()["metric_type"]

    def test_timestamp_ends_with_z(self):
        assert self._run()["timestamp"].endswith("Z")

    def test_details_has_disk_summary(self):
        result = self._run()
        assert "disk_summary" in result["details"]
        summary = result["details"]["disk_summary"]
        assert "total_human" in summary
        assert "used_human" in summary
        assert "free_human" in summary

    def test_details_has_path(self):
        result = self._run()
        assert "path" in result["details"]
        assert len(result["details"]["path"]) > 0


# ─── Test: Status Thresholds ───────────────────────────────────────────────────

class TestDiskCheckThresholds:

    def test_low_disk_is_ok(self):
        result = run_check(client=MockMonitoringClient(40.0), path="tests")
        assert result["status"] == Status.OK
        assert result["passed"] is True

    def test_disk_at_warning_threshold(self):
        result = run_check(
            warning_threshold=75.0,
            critical_threshold=85.0,
            client=MockMonitoringClient(75.0),
            path="tests"
        )
        assert result["status"] == Status.WARNING
        assert result["passed"] is False

    def test_disk_at_critical_threshold(self):
        result = run_check(
            warning_threshold=75.0,
            critical_threshold=85.0,
            client=MockMonitoringClient(85.0),
            path="tests"
        )
        assert result["status"] == Status.CRITICAL
        assert result["passed"] is False

    def test_disk_just_below_warning(self):
        result = run_check(
            warning_threshold=75.0,
            critical_threshold=85.0,
            client=MockMonitoringClient(74.9),
            path="tests"
        )
        assert result["status"] == Status.OK

    def test_custom_thresholds_respected(self):
        result = run_check(
            warning_threshold=20.0,
            critical_threshold=30.0,
            client=MockMonitoringClient(35.0),
            path="tests"
        )
        assert result["status"] == Status.CRITICAL

    def test_value_is_rounded(self):
        result = run_check(client=MockMonitoringClient(72.345), path="tests")
        assert result["value"] == 72.3


# ─── Test: Diagnosis Text ─────────────────────────────────────────────────────

class TestDiskCheckDiagnosis:

    def test_ok_diagnosis_mentions_normal(self):
        result = run_check(client=MockMonitoringClient(30.0), path="tests")
        assert "normal" in result["diagnosis"].lower()

    def test_ok_has_no_recommendation(self):
        result = run_check(client=MockMonitoringClient(30.0), path="tests")
        assert result["recommendation"] == ""

    def test_critical_diagnosis_mentions_critically_high(self):
        result = run_check(
            critical_threshold=85.0,
            client=MockMonitoringClient(90.0),
            path="tests"
        )
        assert "critically high" in result["diagnosis"].lower()

    def test_critical_has_recommendation(self):
        result = run_check(
            critical_threshold=85.0,
            client=MockMonitoringClient(90.0),
            path="tests"
        )
        assert len(result["recommendation"]) > 0

    def test_ok_no_large_items_fetched(self):
        """When disk is OK, no filesystem scan should happen."""
        result = run_check(client=MockMonitoringClient(30.0), path="tests")
        assert result["details"]["top_large_items"] == []


# ─── Test: Filesystem Scan ────────────────────────────────────────────────────

class TestFilesystemScan:
    """
    Test the large-file scanning logic using a real temporary directory.
    pytest's tmp_path fixture gives us a clean temp dir for each test.
    """

    def test_scan_returns_list(self, tmp_path):
        items = get_top_large_items(str(tmp_path), n=5)
        assert isinstance(items, list)

    def test_scan_finds_large_file(self, tmp_path):
        """Create a 1MB file and verify the scanner finds it."""
        large_file = tmp_path / "bigfile.log"
        large_file.write_bytes(b"x" * (1024 * 1024))  # 1 MB

        items = get_top_large_items(str(tmp_path), n=10)
        # The 1MB file should appear in results
        paths = [i["path"] for i in items]
        assert any("bigfile.log" in p for p in paths), \
            f"bigfile.log not found in scanned items: {paths}"

    def test_scan_sorted_by_size_descending(self, tmp_path):
        """Larger files should appear before smaller files."""
        (tmp_path / "small.txt").write_bytes(b"x" * 100)
        (tmp_path / "large.log").write_bytes(b"x" * (1024 * 1024))

        items = get_top_large_items(str(tmp_path), n=10)
        if len(items) >= 2:
            # First item should be larger than second
            assert items[0]["size_bytes"] >= items[1]["size_bytes"]

    def test_item_has_required_keys(self, tmp_path):
        """Each item in the scan must have expected keys."""
        (tmp_path / "test.txt").write_bytes(b"hello")
        items = get_top_large_items(str(tmp_path), n=5)
        if items:
            item = items[0]
            assert "path" in item
            assert "size_bytes" in item
            assert "size_human" in item
            assert "type" in item
            assert "category" in item

    def test_scan_respects_n_limit(self, tmp_path):
        """Scan should return at most N items."""
        for i in range(20):
            (tmp_path / f"file_{i}.txt").write_bytes(b"x" * 1000)
        items = get_top_large_items(str(tmp_path), n=5)
        assert len(items) <= 5


# ─── Test: Helper Functions ───────────────────────────────────────────────────

class TestHelperFunctions:

    def test_bytes_to_human_bytes(self):
        assert _bytes_to_human(500) == "500.0 B"

    def test_bytes_to_human_kilobytes(self):
        assert _bytes_to_human(2048) == "2.0 KB"

    def test_bytes_to_human_megabytes(self):
        assert _bytes_to_human(5 * 1024 * 1024) == "5.0 MB"

    def test_bytes_to_human_gigabytes(self):
        assert _bytes_to_human(2 * 1024 * 1024 * 1024) == "2.0 GB"

    def test_categorize_log_file(self):
        assert _categorize_file("access.log") == "log"
        assert _categorize_file("error.log.gz") == "log"

    def test_categorize_temp_file(self):
        assert _categorize_file("session.tmp") == "temp"
        assert _categorize_file("cache.cache") == "temp"

    def test_categorize_archive(self):
        assert _categorize_file("backup.tar.gz") == "archive"
        assert _categorize_file("dump.zip") == "archive"

    def test_categorize_database(self):
        assert _categorize_file("data.db") == "database"
        assert _categorize_file("dump.sql") == "database"

    def test_categorize_unknown(self):
        assert _categorize_file("unknown.xyz") == "other"

    def test_disk_summary_has_all_fields(self):
        path = get_disk_path()
        summary = get_disk_summary(path)
        assert "total_bytes" in summary
        assert "used_bytes" in summary
        assert "free_bytes" in summary
        assert "percent_used" in summary
        assert 0 <= summary["percent_used"] <= 100


# ─── Test: RCA ────────────────────────────────────────────────────────────────

class TestDiskRCA:

    def test_rca_ok_result(self):
        check_result = run_check(client=MockMonitoringClient(30.0), path="tests")
        rca = analyze(check_result)
        assert "no issue" in rca["root_cause"].lower()
        assert rca["confidence"] == "HIGH"

    def test_rca_result_has_required_keys(self):
        check_result = run_check(client=MockMonitoringClient(30.0), path="tests")
        rca = analyze(check_result)
        assert "root_cause" in rca
        assert "confidence" in rca
        assert "action_steps" in rca
        assert isinstance(rca["action_steps"], list)

    def test_rca_log_accumulation_rule(self):
        """RCA should identify log files when they dominate large items."""
        fake_result = {
            "status": Status.CRITICAL,
            "value": 90.0,
            "details": {
                "path": "/",
                "disk_summary": {"free_human": "5.0 GB"},
                "top_large_items": [
                    {"path": "/var/log/nginx/access.log",
                     "size_bytes": 500 * 1024 * 1024,
                     "size_human": "500.0 MB",
                     "type": "file", "category": "log"},
                    {"path": "/var/log/syslog",
                     "size_bytes": 300 * 1024 * 1024,
                     "size_human": "300.0 MB",
                     "type": "file", "category": "log"},
                ]
            }
        }
        rca = analyze(fake_result)
        assert "log" in rca["root_cause"].lower()
        assert rca["confidence"] == "HIGH"

    def test_rca_archive_rule(self):
        """RCA should identify archive files correctly."""
        fake_result = {
            "status": Status.CRITICAL,
            "value": 88.0,
            "details": {
                "path": "/",
                "disk_summary": {"free_human": "2.0 GB"},
                "top_large_items": [
                    {"path": "/var/backup/db_dump.sql",
                     "size_bytes": 8 * 1024 * 1024 * 1024,
                     "size_human": "8.0 GB",
                     "type": "file", "category": "database"},
                ]
            }
        }
        rca = analyze(fake_result)
        # Should fire archive/backup rule
        assert any(
            word in rca["root_cause"].lower()
            for word in ["archive", "backup", "database"]
        )

    def test_rca_general_rule_fires_for_critical(self):
        """General disk full rule fires when no specific type dominates."""
        fake_result = {
            "status": Status.CRITICAL,
            "value": 87.0,
            "details": {
                "path": "/",
                "disk_summary": {"free_human": "1.0 GB"},
                "top_large_items": [
                    {"path": "/var/app/data",
                     "size_bytes": 2 * 1024 * 1024 * 1024,
                     "size_human": "2.0 GB",
                     "type": "directory", "category": "other"},
                ]
            }
        }
        rca = analyze(fake_result)
        assert len(rca["root_cause"]) > 0
        assert len(rca["action_steps"]) > 0

    def test_rca_action_steps_nonempty(self):
        """Action steps must always be present."""
        check_result = run_check(
            critical_threshold=10.0,
            client=MockMonitoringClient(50.0),
            path="tests"
        )
        rca = analyze(check_result)
        assert len(rca["action_steps"]) >= 1
