"""
gcp_sim/logging_client.py
─────────────────────────────────────────────────────────────────────────────
SIMULATION MODULE — Fake Google Cloud Logging Client

PURPOSE:
    This module pretends to be the real 'google-cloud-logging' Python SDK.
    It exposes the same method names and return shapes that the real SDK uses,
    but instead of querying GCP's Cloud Logging API, it reads from local
    log files on disk.

REAL GCP EQUIVALENT:
    In a real deployment, you would replace this entire module with calls to:
        from google.cloud import logging as gcp_logging
        client = gcp_logging.Client(project="your-project-id")
        logger = client.logger("nginx-access-log")
        entries = list(logger.list_entries())
    The calling code (health checks, crash-recovery module) would not change.

INTERVIEW TALKING POINT:
    "Cloud Logging in GCP is a centralized log aggregation service. VMs send
     logs via a Logging Agent (Ops Agent). My simulation reads the same local
     Nginx log files that the Ops Agent would forward to Cloud Logging in
     production. The calling code is identical — only the transport layer
     changes."
"""

import os
import re
from datetime import datetime, timezone
from typing import Iterator, Optional

# ─── Default log paths ────────────────────────────────────────────────────────
# In the Docker container, Nginx writes to these paths.
# In real GCP, the Ops Agent collects these same files and ships them to
# Cloud Logging under the log name "nginx_access" / "nginx_error".
DEFAULT_NGINX_ACCESS_LOG = "/var/log/nginx/access.log"
DEFAULT_NGINX_ERROR_LOG  = "/var/log/nginx/error.log"

# Fallback paths for local development on Windows (outside Docker)
FALLBACK_ACCESS_LOG = os.path.join(
    os.path.dirname(__file__), "..", "docker", "nginx_logs", "access.log"
)
FALLBACK_ERROR_LOG = os.path.join(
    os.path.dirname(__file__), "..", "docker", "nginx_logs", "error.log"
)


def _make_log_entry(text: str, severity: str, log_name: str, timestamp: Optional[datetime] = None) -> dict:
    """
    Build a response dict that mirrors a Cloud Logging LogEntry.

    Real SDK equivalent:
        google.cloud.logging_v2.entries.LogEntry
        Fields: log_name, resource, timestamp, severity, payload
    """
    return {
        "log_name": f"projects/cloudguard-demo/logs/{log_name}",
        "resource": {
            "type": "gce_instance",
            "labels": {
                "instance_id": "1234567890123456789",
                "zone": "us-central1-a",
                "project_id": "cloudguard-demo"
            }
        },
        "timestamp": (timestamp or datetime.now(timezone.utc)).isoformat(),
        "severity": severity,
        "text_payload": text
    }


class SimulatedLoggingClient:
    """
    SIMULATION of google.cloud.logging.Client

    A real Cloud Logging client authenticates with GCP and queries log entries
    via the Cloud Logging API. This client reads the equivalent log files from
    the local filesystem instead.

    Severity levels match the real Cloud Logging severity enum:
        DEFAULT, DEBUG, INFO, NOTICE, WARNING, ERROR, CRITICAL, ALERT, EMERGENCY
    """

    def __init__(self, project_id: str = "cloudguard-demo"):
        """
        Initialize the client.

        Real SDK equivalent:
            from google.cloud import logging as gcp_logging
            client = gcp_logging.Client(project=project_id, credentials=...)
        """
        # SIMULATION: no GCP authentication. Just store config.
        self.project_id = project_id

    def list_entries(
        self,
        log_name: str = "nginx_access",
        max_entries: int = 100,
        severity_filter: Optional[str] = None
    ) -> Iterator[dict]:
        """
        Yield log entries from the appropriate local log file.

        Real SDK equivalent:
            logger = client.logger(log_name)
            for entry in logger.list_entries(filter_=f'severity>={severity_filter}'):
                process(entry)

        Args:
            log_name:       Which log to read. "nginx_access" or "nginx_error".
            max_entries:    Maximum number of entries to return.
            severity_filter: If set, only yield entries at this severity or above.

        Yields:
            dict: LogEntry-shaped dicts matching Cloud Logging's response format.
        """
        # Pick the right log file depending on which log was requested
        if log_name == "nginx_access":
            log_path = self._resolve_log_path(DEFAULT_NGINX_ACCESS_LOG, FALLBACK_ACCESS_LOG)
            severity = "INFO"
        elif log_name == "nginx_error":
            log_path = self._resolve_log_path(DEFAULT_NGINX_ERROR_LOG, FALLBACK_ERROR_LOG)
            severity = "ERROR"
        elif log_name == "auth":
            log_path = self._resolve_log_path(
                "/var/log/auth.log",
                os.path.join(os.path.dirname(__file__), "..", "docker", "system_logs", "auth.log")
            )
            severity = "DEFAULT"
        else:
            # Generic: try to find a log file with that name in the docker/system_logs dir
            log_path = self._resolve_log_path(
                f"/var/log/{log_name}.log",
                os.path.join(os.path.dirname(__file__), "..", "docker", "system_logs", f"{log_name}.log")
            )
            severity = "DEFAULT"

        if not log_path:
            # SIMULATION: return empty if log file doesn't exist yet
            return

        # SIMULATION: read the local log file line by line
        yielded = 0
        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                # Read from the end of the file backwards so we get newest entries first
                # (matching Cloud Logging's default order_by="timestamp desc")
                lines = f.readlines()
                for line in reversed(lines):
                    line = line.strip()
                    if not line:
                        continue
                    entry = _make_log_entry(
                        text=line,
                        severity=self._infer_severity(line, severity),
                        log_name=log_name
                    )
                    if severity_filter and not self._meets_severity(entry["severity"], severity_filter):
                        continue
                    yield entry
                    yielded += 1
                    if yielded >= max_entries:
                        break
        except FileNotFoundError:
            # Log file doesn't exist — not an error, just no entries to return
            return

    def get_recent_errors(self, log_name: str = "nginx_error", max_entries: int = 50) -> list:
        """
        Convenience method: return a list of ERROR-and-above log entries.

        Real SDK equivalent:
            client.logger(log_name).list_entries(
                filter_='severity>=ERROR',
                order_by=google.cloud.logging.DESCENDING
            )
        """
        return list(self.list_entries(
            log_name=log_name,
            max_entries=max_entries,
            severity_filter="ERROR"
        ))

    @staticmethod
    def _resolve_log_path(primary: str, fallback: str) -> Optional[str]:
        """
        Return the first path that exists on disk, or None.
        Primary path is the Docker container path; fallback is for local dev.
        """
        if os.path.exists(primary):
            return primary
        fallback_resolved = os.path.normpath(fallback)
        if os.path.exists(fallback_resolved):
            return fallback_resolved
        return None

    @staticmethod
    def _infer_severity(line: str, default: str) -> str:
        """
        Guess log severity from the log line text.
        Cloud Logging uses these severity strings exactly.
        """
        line_lower = line.lower()
        if "crit" in line_lower or "emerg" in line_lower:
            return "CRITICAL"
        if "error" in line_lower or "failed" in line_lower:
            return "ERROR"
        if "warn" in line_lower:
            return "WARNING"
        if "notice" in line_lower:
            return "NOTICE"
        if "debug" in line_lower:
            return "DEBUG"
        return default

    # Severity ordering that matches Cloud Logging's numeric levels
    _SEVERITY_ORDER = {
        "DEFAULT": 0, "DEBUG": 100, "INFO": 200, "NOTICE": 300,
        "WARNING": 400, "ERROR": 500, "CRITICAL": 600,
        "ALERT": 700, "EMERGENCY": 800
    }

    def _meets_severity(self, entry_severity: str, min_severity: str) -> bool:
        """Return True if entry_severity is >= min_severity."""
        entry_level = self._SEVERITY_ORDER.get(entry_severity.upper(), 0)
        min_level   = self._SEVERITY_ORDER.get(min_severity.upper(), 0)
        return entry_level >= min_level


def get_client(project_id: str = "cloudguard-demo") -> SimulatedLoggingClient:
    """
    Factory function — returns the simulation client.

    REAL GCP SWAP POINT:
        To use real Cloud Logging, replace this function body with:
            from google.cloud import logging as gcp_logging
            return gcp_logging.Client(project=project_id)
        Everything that calls get_client() continues to work unchanged.
    """
    # SIMULATION: returns a local file-backed client, not a real GCP client.
    return SimulatedLoggingClient(project_id=project_id)
