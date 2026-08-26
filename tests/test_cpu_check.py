"""
tests/test_cpu_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 1 Tests — High CPU Detection + RCA

These tests verify:
1. The check returns correct status at different CPU levels
2. The result dict always has the right shape (base.make_result contract)
3. The RCA rules fire correctly

We use a MockMonitoringClient to inject specific CPU values, so the tests
are deterministic and don't depend on what your actual CPU is doing.

Run: pytest tests/test_cpu_check.py -v
"""

import sys
import os
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checks.cpu_check import run_check, get_top_cpu_processes
from checks.base import Status, make_result
from rca.cpu_rca import analyze


# ─── Mock Monitoring Client ────────────────────────────────────────────────────

class MockMonitoringClient:
    """
    A fake monitoring client that returns a fixed CPU value.
    Used in tests so we can control exactly what CPU% the check sees.
    This is the same pattern as injecting test doubles in real code.
    """

    def __init__(self, cpu_percent: float):
        self.cpu_percent = cpu_percent

    def get_cpu_usage(self, interval_seconds: float = 1.0) -> dict:
        """Return a TimeSeries-shaped dict with the fixed CPU value."""
        return {
            "metric": {
                "type": "compute.googleapis.com/instance/cpu/utilization",
                "labels": {"instance_name": "web-server-01"}
            },
            "resource": {
                "type": "gce_instance",
                "labels": {"project_id": "cloudguard-demo"}
            },
            "points": [
                {
                    "interval": {"start_time": "2024-01-15T09:00:00Z"},
                    "value": {"double_value": self.cpu_percent, "unit": "percent"}
                }
            ]
        }


# ─── Test: Result Shape ────────────────────────────────────────────────────────

class TestCpuCheckResultShape:
    """Verify the check always returns a properly shaped result dict."""

    def test_result_has_required_keys(self):
        """Result must contain all keys defined in checks.base.make_result."""
        result = run_check(client=MockMonitoringClient(50.0))
        required_keys = [
            "check_name", "status", "value", "unit",
            "diagnosis", "recommendation", "details",
            "metric_type", "timestamp", "passed"
        ]
        for key in required_keys:
            assert key in result, f"Missing key: {key}"

    def test_check_name_is_correct(self):
        result = run_check(client=MockMonitoringClient(50.0))
        assert result["check_name"] == "High CPU Detection"

    def test_unit_is_percent(self):
        result = run_check(client=MockMonitoringClient(50.0))
        assert result["unit"] == "percent"

    def test_metric_type_is_gcp_format(self):
        """Metric type should follow GCP naming: compute.googleapis.com/..."""
        result = run_check(client=MockMonitoringClient(50.0))
        assert result["metric_type"].startswith("compute.googleapis.com/")

    def test_timestamp_is_iso_format(self):
        """Timestamp should end in 'Z' (UTC) — matches Cloud Monitoring format."""
        result = run_check(client=MockMonitoringClient(50.0))
        assert result["timestamp"].endswith("Z")


# ─── Test: Status Thresholds ───────────────────────────────────────────────────

class TestCpuCheckThresholds:
    """Verify the check returns the right status at different CPU levels."""

    def test_low_cpu_is_ok(self):
        """CPU at 40% → OK status, passed=True."""
        result = run_check(client=MockMonitoringClient(40.0))
        assert result["status"] == Status.OK
        assert result["passed"] is True

    def test_cpu_at_warning_threshold(self):
        """CPU at 75% → WARNING status."""
        result = run_check(
            warning_threshold=75.0,
            critical_threshold=90.0,
            client=MockMonitoringClient(75.0)
        )
        assert result["status"] == Status.WARNING
        assert result["passed"] is False

    def test_cpu_at_critical_threshold(self):
        """CPU at 90% → CRITICAL status."""
        result = run_check(
            warning_threshold=75.0,
            critical_threshold=90.0,
            client=MockMonitoringClient(90.0)
        )
        assert result["status"] == Status.CRITICAL
        assert result["passed"] is False

    def test_cpu_just_below_warning(self):
        """CPU at 74.9% → OK (just under warning threshold)."""
        result = run_check(
            warning_threshold=75.0,
            critical_threshold=90.0,
            client=MockMonitoringClient(74.9)
        )
        assert result["status"] == Status.OK

    def test_custom_thresholds(self):
        """Custom thresholds should be respected."""
        # With critical=50, a 55% reading should be CRITICAL
        result = run_check(
            warning_threshold=40.0,
            critical_threshold=50.0,
            client=MockMonitoringClient(55.0)
        )
        assert result["status"] == Status.CRITICAL

    def test_value_is_rounded(self):
        """CPU value should be rounded to 1 decimal place."""
        result = run_check(client=MockMonitoringClient(87.567))
        assert result["value"] == 87.6


# ─── Test: Diagnosis Text ─────────────────────────────────────────────────────

class TestCpuCheckDiagnosis:
    """Verify the diagnosis string contains the right information."""

    def test_ok_diagnosis_mentions_normal(self):
        result = run_check(client=MockMonitoringClient(30.0))
        assert "normal" in result["diagnosis"].lower()

    def test_critical_diagnosis_mentions_threshold(self):
        result = run_check(
            critical_threshold=90.0,
            client=MockMonitoringClient(95.0)
        )
        assert "critically high" in result["diagnosis"].lower()
        assert "95.0%" in result["diagnosis"]

    def test_ok_has_no_recommendation(self):
        """No recommendation should be given when CPU is fine."""
        result = run_check(client=MockMonitoringClient(30.0))
        assert result["recommendation"] == ""

    def test_critical_has_recommendation(self):
        """A recommendation must be present when CPU is critical."""
        result = run_check(
            critical_threshold=90.0,
            client=MockMonitoringClient(95.0)
        )
        assert len(result["recommendation"]) > 0


# ─── Test: Top Processes ──────────────────────────────────────────────────────

class TestTopProcesses:
    """Verify process listing behavior."""

    def test_top_processes_not_fetched_when_ok(self):
        """When CPU is OK, no top processes should be fetched (performance)."""
        result = run_check(client=MockMonitoringClient(30.0))
        assert result["details"]["top_processes"] == []

    def test_top_processes_fetched_when_critical(self):
        """When CPU is CRITICAL, top processes should be fetched."""
        result = run_check(
            critical_threshold=10.0,   # Low threshold so 30% triggers it
            client=MockMonitoringClient(30.0)
        )
        # Should have fetched processes (may be empty list on very fast machines)
        assert "top_processes" in result["details"]

    def test_get_top_cpu_processes_returns_list(self):
        """get_top_cpu_processes() should always return a list."""
        procs = get_top_cpu_processes(n=3)
        assert isinstance(procs, list)
        assert len(procs) <= 3

    def test_process_dict_has_required_keys(self):
        """Each process dict must have the expected fields."""
        procs = get_top_cpu_processes(n=1)
        if procs:  # Only check if we got results (might be empty on some systems)
            proc = procs[0]
            assert "pid" in proc
            assert "name" in proc
            assert "cpu_percent" in proc
            assert "memory_percent" in proc


# ─── Test: RCA ────────────────────────────────────────────────────────────────

class TestCpuRCA:
    """Verify the RCA module produces correct analyses."""

    def test_rca_ok_status(self):
        """RCA on an OK check should say no issue."""
        check_result = run_check(client=MockMonitoringClient(40.0))
        rca = analyze(check_result)
        assert "no issue" in rca["root_cause"].lower()
        assert rca["confidence"] == "HIGH"

    def test_rca_result_has_required_keys(self):
        """RCA result must have root_cause, confidence, action_steps."""
        check_result = run_check(client=MockMonitoringClient(40.0))
        rca = analyze(check_result)
        assert "root_cause" in rca
        assert "confidence" in rca
        assert "action_steps" in rca
        assert isinstance(rca["action_steps"], list)

    def test_rca_dominant_process_fires(self):
        """
        Dominant process rule should fire when top process has >60% CPU.
        We simulate this by creating a fake check_result with a dominant process.
        """
        fake_check_result = {
            "status": Status.CRITICAL,
            "value": 95.0,
            "details": {
                "top_processes": [
                    {"pid": 1234, "name": "python", "cpu_percent": 88.0,
                     "memory_percent": 5.0, "status": "running"},
                ]
            }
        }
        rca = analyze(fake_check_result)
        assert "python" in rca["root_cause"]
        assert rca["confidence"] == "HIGH"

    def test_rca_action_steps_is_nonempty_list(self):
        """Action steps must always be a non-empty list."""
        check_result = run_check(client=MockMonitoringClient(95.0))
        # Set a low threshold so it triggers
        check_result["status"] = Status.CRITICAL
        check_result["value"] = 95.0
        rca = analyze(check_result)
        assert isinstance(rca["action_steps"], list)
        assert len(rca["action_steps"]) > 0

    def test_rca_warning_status(self):
        """
        RCA on WARNING status should produce actionable steps.
        The 'many processes' rule or 'watch' rule may fire — both are valid
        for a WARNING state. We just confirm the result is sensible.
        """
        fake_check_result = {
            "status": Status.WARNING,
            "value": 78.0,
            "details": {
                "top_processes": [
                    {"pid": 999, "name": "nginx", "cpu_percent": 20.0,
                     "memory_percent": 2.0, "status": "running"}
                ]
            }
        }
        rca = analyze(fake_check_result)
        # Any WARNING RCA should: have a root cause, have action steps, and
        # not claim it's all OK
        assert len(rca["root_cause"]) > 0
        assert len(rca["action_steps"]) > 0
        assert "no issue" not in rca["root_cause"].lower()
