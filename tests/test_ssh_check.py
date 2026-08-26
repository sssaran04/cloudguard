"""
tests/test_ssh_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 4 Tests — SSH Auth Failures + RCA
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checks.ssh_auth_check import (
    run_check,
    parse_ssh_failure,
    DEFAULT_SSH_WARNING,
    DEFAULT_SSH_CRITICAL,
)
from rca.ssh_auth_rca import analyze
from checks.base import Status


class MockLoggingClient:
    def __init__(self, log_lines: list[str]):
        self.logs = [{"text_payload": line} for line in log_lines]

    def list_entries(self, log_name: str = "auth", max_entries: int = 100, severity_filter: str | None = None) -> list[dict]:
        return self.logs


class TestSSHParsing:
    def test_parse_failed_password_invalid_user(self):
        line = "Aug 26 12:00:00 server sshd[123]: Failed password for invalid user admin from 10.0.0.1 port 22 ssh2"
        res = parse_ssh_failure(line)
        assert res is not None
        assert res["user"] == "admin"
        assert res["ip"] == "10.0.0.1"

    def test_parse_failed_password_valid_user(self):
        line = "Aug 26 12:00:00 server sshd[123]: Failed password for root from 192.168.1.5 port 22 ssh2"
        res = parse_ssh_failure(line)
        assert res is not None
        assert res["user"] == "root"
        assert res["ip"] == "192.168.1.5"

    def test_parse_connection_closed(self):
        line = "Aug 26 12:00:00 server sshd[123]: Connection closed by authenticating user root 10.10.10.10 port 2222"
        res = parse_ssh_failure(line)
        assert res is not None
        assert res["user"] == "root"
        assert res["ip"] == "10.10.10.10"

    def test_parse_invalid_user(self):
        line = "Aug 26 12:00:00 server sshd[123]: Invalid user test from 8.8.8.8"
        res = parse_ssh_failure(line)
        assert res is not None
        assert res["user"] == "test"
        assert res["ip"] == "8.8.8.8"

    def test_parse_non_sshd_ignored(self):
        line = "Aug 26 12:00:00 server sudo[123]: pam_unix(sudo:auth): authentication failure; logname= uid=1000"
        assert parse_ssh_failure(line) is None


class TestSSHCheck:
    def test_empty_logs_is_ok(self):
        result = run_check(client=MockLoggingClient([]))
        assert result["status"] == Status.OK
        assert result["value"] == 0

    def test_critical_threshold(self):
        logs = ["sshd[1]: Failed password for root from 1.1.1.1 port 22"] * 25
        result = run_check(client=MockLoggingClient(logs))
        assert result["status"] == Status.CRITICAL
        assert result["value"] == 25

    def test_warning_threshold(self):
        logs = ["sshd[1]: Failed password for root from 1.1.1.1 port 22"] * 6
        result = run_check(client=MockLoggingClient(logs))
        assert result["status"] == Status.WARNING
        assert result["value"] == 6

    def test_top_ips_sorted(self):
        logs = (
            ["sshd[1]: Failed password for a from 1.1.1.1"] * 5 +
            ["sshd[1]: Failed password for b from 2.2.2.2"] * 10 +
            ["sshd[1]: Failed password for c from 3.3.3.3"] * 2
        )
        result = run_check(client=MockLoggingClient(logs))
        top_ips = result["details"]["top_ips"]
        assert len(top_ips) == 3
        assert top_ips[0]["ip"] == "2.2.2.2"
        assert top_ips[0]["count"] == 10
        assert top_ips[1]["ip"] == "1.1.1.1"


class TestSSHRCA:
    def test_rca_ok(self):
        result = run_check(client=MockLoggingClient([]))
        rca = analyze(result)
        assert "normal background noise" in rca["root_cause"].lower()

    def test_rca_single_ip_brute_force(self):
        # 20 failures from one IP -> CRITICAL, single IP brute force
        logs = ["sshd[1]: Failed password for root from 9.9.9.9"] * 20
        result = run_check(client=MockLoggingClient(logs))
        rca = analyze(result)
        assert "Targeted Brute Force Attack" in rca["root_cause"]
        assert "9.9.9.9" in rca["root_cause"]

    def test_rca_distributed_botnet(self):
        # Failures from many IPs
        logs = [f"sshd[1]: Failed password for root from 10.0.0.{i}" for i in range(25)]
        result = run_check(client=MockLoggingClient(logs))
        rca = analyze(result)
        assert "Distributed Brute Force Attack" in rca["root_cause"]
        assert "botnet" in rca["root_cause"]

    def test_rca_general_failures(self):
        # 2 IPs, neither is >70%
        logs = (
            ["sshd[1]: Failed password for a from 1.1.1.1"] * 10 +
            ["sshd[1]: Failed password for b from 2.2.2.2"] * 10
        )
        result = run_check(client=MockLoggingClient(logs))
        rca = analyze(result)
        assert "Elevated SSH login failures" in rca["root_cause"]
        assert rca["confidence"] == "LOW"
