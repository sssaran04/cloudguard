"""
tests/test_nginx_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 3 Tests — Nginx Error Log Parsing + RCA

We use a MockLoggingClient to inject synthetic Nginx log lines.
This ensures deterministic tests without needing actual Nginx running.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checks.nginx_check import (
    run_check,
    parse_status_code,
    DEFAULT_NGINX_THRESHOLD_WARNING,
    DEFAULT_NGINX_THRESHOLD_CRITICAL,
)
from rca.nginx_rca import analyze
from checks.base import Status


# ─── Mock Logging Client ───────────────────────────────────────────────────────

class MockLoggingClient:
    """Fake logging client that returns predefined log lines."""
    def __init__(self, log_lines: list[str]):
        # The real client returns a list of dicts with 'text_payload'
        self.logs = [{"text_payload": line} for line in log_lines]

    def list_entries(self, log_name: str = "nginx_access", max_entries: int = 100, severity_filter: str | None = None) -> list[dict]:
        return self.logs


# Helper function to generate log lines easily
def make_log(status_code: int) -> str:
    return f'127.0.0.1 - - [26/Aug/2026:12:00:00 +0000] "GET /api HTTP/1.1" {status_code} 524 "-" "curl/7.68.0"'


# ─── Test: Parsing Logic ──────────────────────────────────────────────────────

class TestNginxParsing:
    def test_parse_status_code_valid(self):
        line = '192.168.1.1 - - [26/Aug/2024:12:00:00 +0000] "GET / HTTP/1.1" 200 612 "-" "Mozilla"'
        assert parse_status_code(line) == 200

    def test_parse_status_code_502(self):
        line = '10.0.0.1 - - [26/Aug/2024:12:05:00 +0000] "POST /api HTTP/2.0" 502 120 "-" "curl"'
        assert parse_status_code(line) == 502

    def test_parse_status_code_invalid_format(self):
        line = "This is just some random garbage text that isn't a log line"
        assert parse_status_code(line) is None


# ─── Test: Health Check Results ───────────────────────────────────────────────

class TestNginxCheck:
    def test_empty_logs_is_ok(self):
        client = MockLoggingClient([])
        result = run_check(client=client)
        assert result["status"] == Status.OK
        assert result["value"] == 0.0
        assert result["details"]["total_requests"] == 0

    def test_all_200s_is_ok(self):
        client = MockLoggingClient([make_log(200) for _ in range(10)])
        result = run_check(client=client)
        assert result["status"] == Status.OK
        assert result["value"] == 0.0
        assert result["details"]["total_requests"] == 10

    def test_critical_threshold(self):
        # 9 requests are 200, 1 request is 500 (10% error rate -> CRITICAL by default)
        logs = [make_log(200)] * 9 + [make_log(500)]
        client = MockLoggingClient(logs)
        result = run_check(client=client)
        assert result["status"] == Status.CRITICAL
        assert result["value"] == 10.0

    def test_warning_threshold(self):
        # 19 requests are 200, 1 request is 502 (5% error rate -> WARNING by default)
        logs = [make_log(200)] * 19 + [make_log(502)]
        client = MockLoggingClient(logs)
        result = run_check(client=client)
        assert result["status"] == Status.WARNING
        assert result["value"] == 5.0

    def test_4xx_does_not_trigger_5xx_alert(self):
        # 50% 404 errors should NOT trigger the 5xx alert
        logs = [make_log(200)] * 5 + [make_log(404)] * 5
        client = MockLoggingClient(logs)
        result = run_check(client=client)
        assert result["status"] == Status.OK
        assert result["value"] == 0.0
        assert result["details"]["error_4xx_count"] == 5

    def test_top_error_codes_sorting(self):
        # 3x 502, 2x 500, 1x 404
        logs = [make_log(502)] * 3 + [make_log(500)] * 2 + [make_log(404)] + [make_log(200)] * 10
        client = MockLoggingClient(logs)
        result = run_check(client=client)
        top_errors = result["details"]["top_error_codes"]
        assert len(top_errors) == 3
        assert top_errors[0]["code"] == 502
        assert top_errors[0]["count"] == 3
        assert top_errors[1]["code"] == 500
        assert top_errors[2]["code"] == 404


# ─── Test: RCA Engine ─────────────────────────────────────────────────────────

class TestNginxRCA:
    def _run_rca_with_logs(self, logs: list[str]) -> dict:
        client = MockLoggingClient(logs)
        check_result = run_check(client=client)
        return analyze(check_result)

    def test_rca_ok(self):
        rca = self._run_rca_with_logs([make_log(200)] * 10)
        assert "normal" in rca["root_cause"].lower()

    def test_rca_bad_gateway(self):
        # Mostly 502s
        logs = [make_log(502)] * 5 + [make_log(200)] * 5
        rca = self._run_rca_with_logs(logs)
        assert "502" in rca["root_cause"]
        assert "upstream" in rca["root_cause"].lower()

    def test_rca_internal_server_error(self):
        # Mostly 500s
        logs = [make_log(500)] * 5 + [make_log(200)] * 5
        rca = self._run_rca_with_logs(logs)
        assert "500" in rca["root_cause"]
        assert "crashing" in rca["root_cause"].lower()

    def test_rca_service_unavailable(self):
        # Mostly 503s
        logs = [make_log(503)] * 5 + [make_log(200)] * 5
        rca = self._run_rca_with_logs(logs)
        assert "503" in rca["root_cause"]
        assert "maintenance" in rca["root_cause"].lower()

    def test_rca_forbidden(self):
        # To trigger this, we need the check to be WARNING or CRITICAL.
        # But wait, our check only triggers on 5xx errors!
        # If we manually set the status to WARNING, we can test the RCA rule.
        fake_result = {
            "status": Status.WARNING,
            "value": 0.0,
            "details": {
                "top_error_codes": [{"code": 403, "count": 10}]
            }
        }
        rca = analyze(fake_result)
        assert "403" in rca["root_cause"]
        assert "permissions" in rca["root_cause"].lower()

    def test_rca_general_5xx(self):
        # A mix of 5xx errors where no single one dominates strongly enough to hit a specific rule
        # Actually, our rules just take the absolute top one.
        # But if the top is something unhandled like 501 Not Implemented, it falls to general.
        logs = [make_log(501)] * 5 + [make_log(200)] * 5
        rca = self._run_rca_with_logs(logs)
        assert "high rate" in rca["root_cause"].lower()
        assert "5xx" in rca["root_cause"].lower()
