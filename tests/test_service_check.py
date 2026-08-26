"""
tests/test_service_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 5 Tests — System Service Health Check + RCA
"""

import os
import sys
import pytest
import subprocess
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checks.service_health_check import run_check, _check_service_running, _check_port_listening
from rca.service_health_rca import analyze
from checks.base import Status


class MockCompletedProcess:
    def __init__(self, returncode: int, stdout: str, stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@patch("checks.service_health_check.run_on_vm")
class TestServiceCheck:
    def test_check_service_running_active(self, mock_run):
        mock_run.return_value = MockCompletedProcess(0, "active\n")
        is_running, state = _check_service_running("nginx")
        assert is_running is True
        assert state == "active"
        mock_run.assert_called_with(["systemctl", "is-active", "nginx"])

    def test_check_service_running_failed(self, mock_run):
        mock_run.return_value = MockCompletedProcess(3, "failed\n")
        is_running, state = _check_service_running("nginx")
        assert is_running is False
        assert state == "failed"

    def test_check_port_listening_yes(self, mock_run):
        mock_run.return_value = MockCompletedProcess(0, "tcp   LISTEN 0 511 0.0.0.0:80 0.0.0.0:*")
        is_listening = _check_port_listening(80)
        assert is_listening is True

    def test_check_port_listening_no(self, mock_run):
        mock_run.return_value = MockCompletedProcess(1, "")
        is_listening = _check_port_listening(80)
        assert is_listening is False

    def test_run_check_all_ok(self, mock_run):
        # We need to mock the returns for two services (nginx, sshd) 
        # Each service does 2 calls (systemctl, ss)
        # So 4 calls total.
        def side_effect(cmd, **kwargs):
            if cmd[0] == "systemctl":
                return MockCompletedProcess(0, "active\n")
            elif cmd[0] == "bash":
                return MockCompletedProcess(0, "listening...")
            return MockCompletedProcess(1, "")
            
        mock_run.side_effect = side_effect
        
        result = run_check()
        assert result["status"] == Status.OK
        assert result["value"] == 100
        assert len(result["details"]["failed_services"]) == 0

    def test_run_check_service_stopped(self, mock_run):
        def side_effect(cmd, **kwargs):
            if cmd[0] == "systemctl" and "nginx" in cmd:
                return MockCompletedProcess(3, "inactive\n")
            elif cmd[0] == "bash" and "80" in cmd[-1]:
                return MockCompletedProcess(1, "")
            elif cmd[0] == "systemctl" and "sshd" in cmd:
                return MockCompletedProcess(0, "active\n")
            elif cmd[0] == "bash" and "22" in cmd[-1]:
                return MockCompletedProcess(0, "listening...")
            return MockCompletedProcess(1, "")
            
        mock_run.side_effect = side_effect
        
        result = run_check()
        assert result["status"] == Status.CRITICAL
        assert result["value"] == 50
        assert len(result["details"]["failed_services"]) == 1
        assert result["details"]["failed_services"][0]["service"] == "nginx"
        assert result["details"]["failed_services"][0]["is_running"] is False


class TestServiceRCA:
    def test_rca_ok(self):
        result = {"status": Status.OK}
        rca = analyze(result)
        assert "All core system services are running correctly" in rca["root_cause"]

    def test_rca_service_stopped(self):
        result = {
            "status": Status.CRITICAL,
            "details": {
                "failed_services": [
                    {"service": "nginx", "is_running": False, "systemd_state": "failed", "is_listening": False}
                ]
            }
        }
        rca = analyze(result)
        assert "have crashed or are stopped: nginx" in rca["root_cause"]
        assert any("systemctl restart nginx" in action for action in rca["action_steps"])

    def test_rca_service_not_listening(self):
        result = {
            "status": Status.CRITICAL,
            "details": {
                "failed_services": [
                    {"service": "nginx", "is_running": True, "systemd_state": "active", "is_listening": False, "expected_port": 80}
                ]
            }
        }
        rca = analyze(result)
        assert "NOT listening on their expected ports: nginx" in rca["root_cause"]
        assert any("stole port 80" in action for action in rca["action_steps"])
