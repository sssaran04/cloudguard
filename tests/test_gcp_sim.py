#!/usr/bin/env python3
"""
tests/test_gcp_sim.py
─────────────────────────────────────────────────────────────────────────────
Phase 0 Smoke Tests — GCP Simulation Layer

These tests verify that the gcp_sim clients can be imported and return
data in the expected shape. They run entirely locally with no GCP access.

Run: pytest tests/test_gcp_sim.py -v
"""

import pytest
import sys
import os

# Add project root to path so we can import from gcp_sim
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gcp_sim import monitoring_client, logging_client
import json


class TestMonitoringClient:
    """Tests for the simulated Cloud Monitoring client."""

    def setup_method(self):
        """Create a fresh client before each test."""
        self.client = monitoring_client.get_client()

    def test_client_creation(self):
        """get_client() should return a SimulatedMonitoringClient."""
        assert self.client is not None
        assert self.client.project_id == "cloudguard-demo"

    def test_cpu_usage_returns_dict(self):
        """get_cpu_usage() should return a TimeSeries-shaped dict."""
        result = self.client.get_cpu_usage(interval_seconds=0.1)
        assert isinstance(result, dict)
        assert "metric" in result
        assert "points" in result

    def test_cpu_usage_value_in_range(self):
        """CPU usage value should be between 0 and 100."""
        result = self.client.get_cpu_usage(interval_seconds=0.1)
        value = result["points"][0]["value"]["double_value"]
        assert 0.0 <= value <= 100.0, f"CPU value out of range: {value}"

    def test_memory_usage_returns_dict(self):
        """get_memory_usage() should return a TimeSeries-shaped dict."""
        result = self.client.get_memory_usage()
        assert isinstance(result, dict)
        assert "points" in result
        value = result["points"][0]["value"]["double_value"]
        assert 0.0 <= value <= 100.0

    def test_disk_usage_returns_dict(self):
        """get_disk_usage() should return a TimeSeries-shaped dict."""
        # Use a path that exists on any OS
        import os
        path = "C:\\" if os.name == "nt" else "/"
        result = self.client.get_disk_usage(path=path)
        assert isinstance(result, dict)
        assert "points" in result

    def test_metric_type_format(self):
        """Metric type should follow GCP naming convention."""
        result = self.client.get_cpu_usage(interval_seconds=0.1)
        metric_type = result["metric"]["type"]
        assert metric_type.startswith("compute.googleapis.com/")

    def test_resource_type_is_gce_instance(self):
        """Resource type should be gce_instance (matching GCP VM resource type)."""
        result = self.client.get_cpu_usage(interval_seconds=0.1)
        assert result["resource"]["type"] == "gce_instance"


class TestLoggingClient:
    """Tests for the simulated Cloud Logging client."""

    def setup_method(self):
        """Create a fresh client before each test."""
        self.client = logging_client.get_client()

    def test_client_creation(self):
        """get_client() should return a SimulatedLoggingClient."""
        assert self.client is not None
        assert self.client.project_id == "cloudguard-demo"

    def test_list_entries_nonexistent_log(self):
        """list_entries() should return empty iterator for missing log files."""
        entries = list(self.client.list_entries(log_name="nonexistent_log_xyz"))
        assert entries == []

    def test_get_recent_errors_returns_list(self):
        """get_recent_errors() should always return a list (even if empty)."""
        result = self.client.get_recent_errors()
        assert isinstance(result, list)

    def test_severity_filter(self):
        """_meets_severity should correctly compare severity levels."""
        assert self.client._meets_severity("ERROR", "WARNING") is True
        assert self.client._meets_severity("INFO", "ERROR") is False
        assert self.client._meets_severity("ERROR", "ERROR") is True
        assert self.client._meets_severity("CRITICAL", "INFO") is True


class TestVMMetadata:
    """Tests for the simulated VM metadata JSON."""

    def test_vm_metadata_file_exists(self):
        """gcp_sim/vm_metadata.json should exist."""
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "gcp_sim", "vm_metadata.json"
        )
        assert os.path.exists(path), f"vm_metadata.json not found at {path}"

    def test_vm_metadata_valid_json(self):
        """vm_metadata.json should be valid JSON."""
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "gcp_sim", "vm_metadata.json"
        )
        with open(path) as f:
            data = json.load(f)
        assert "name" in data
        assert "status" in data

    def test_vm_status_is_running(self):
        """Default VM status should be RUNNING."""
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "gcp_sim", "vm_metadata.json"
        )
        with open(path) as f:
            data = json.load(f)
        assert data["status"] == "RUNNING"


class TestFirewallRules:
    """Tests for the simulated firewall rules JSON."""

    def test_firewall_rules_file_exists(self):
        """gcp_sim/firewall_rules.json should exist."""
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "gcp_sim", "firewall_rules.json"
        )
        assert os.path.exists(path)

    def test_firewall_rules_has_http_rule(self):
        """Default firewall rules should include an HTTP (port 80) rule."""
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "gcp_sim", "firewall_rules.json"
        )
        with open(path) as f:
            data = json.load(f)
        rules = data["firewall_rules"]
        http_rules = [
            r for r in rules
            if "allowed" in r
            and any(
                "80" in a.get("ports", [])
                for a in r["allowed"]
            )
        ]
        assert len(http_rules) > 0, "No HTTP (port 80) ingress rule found"

    def test_firewall_rules_has_ssh_rule(self):
        """Default firewall rules should include an SSH (port 22) rule."""
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "gcp_sim", "firewall_rules.json"
        )
        with open(path) as f:
            data = json.load(f)
        rules = data["firewall_rules"]
        ssh_rules = [
            r for r in rules
            if "allowed" in r
            and any(
                "22" in a.get("ports", [])
                for a in r["allowed"]
            )
        ]
        assert len(ssh_rules) > 0, "No SSH (port 22) ingress rule found"
