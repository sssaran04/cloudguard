"""
checks/ssh_auth_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 4 — SSH Authentication Failures Check

WHAT THIS DOES:
    1. Queries the (simulated) Cloud Logging client for recent auth logs
    2. Parses the logs to identify SSH login failures (e.g., "Failed password")
    3. Counts the number of failures and distinct IPs
    4. Returns a standard health check result

REAL GCP EQUIVALENT:
    On real GCP, you can create a log-based metric for SSH failures:
        resource.type="gce_instance"
        logName="projects/my-project/logs/syslog"
        jsonPayload.message:"Failed password for"
    Then create an AlertPolicy for > 10 failures in 5 minutes.
    Alternatively, GCP's Security Command Center (SCC) automatically flags
    brute-force SSH attempts. This check mimics a basic version of that.
"""

import re
from collections import Counter
from gcp_sim import logging_client
from checks.base import make_result, Status

# ─── Configuration ────────────────────────────────────────────────────────────
DEFAULT_SSH_WARNING  = 5    # 5 failures -> WARNING
DEFAULT_SSH_CRITICAL = 20   # 20 failures -> CRITICAL

# Regex to catch standard sshd failure formats on Ubuntu/Debian:
# "Failed password for invalid user root from 192.168.1.100 port 3456 ssh2"
# "Failed password for alice from 10.0.0.5 port 5678 ssh2"
# "Connection closed by authenticating user root 192.168.1.50 port 2222" (sometimes indicates scanning)
_FAILED_PASSWORD_PATTERN = re.compile(
    r"(?:Failed password for (?:invalid user )?(?P<user>\S+) from (?P<ip>\S+))"
    r"|(?:Connection closed by authenticating user (?P<user2>\S+) (?P<ip2>\S+))"
    r"|(?:Invalid user (?P<user3>\S+) from (?P<ip3>\S+))"
)


def parse_ssh_failure(log_line: str) -> dict | None:
    """
    Extract user and IP from an sshd failure log line.
    Returns {"user": str, "ip": str} or None.
    """
    if "sshd" not in log_line:
        return None
        
    match = _FAILED_PASSWORD_PATTERN.search(log_line)
    if match:
        # Group dict will have Nones for the branches of the regex that didn't match
        d = match.groupdict()
        user = d.get("user") or d.get("user2") or d.get("user3") or "unknown"
        ip = d.get("ip") or d.get("ip2") or d.get("ip3") or "unknown"
        return {"user": user, "ip": ip}
        
    return None


def run_check(
    warning_threshold: int = DEFAULT_SSH_WARNING,
    critical_threshold: int = DEFAULT_SSH_CRITICAL,
    client=None,
    lookback_minutes: int = 15,
) -> dict:
    """
    Run the SSH Authentication Failures health check.
    """
    if client is None:
        client = logging_client.get_client()

    try:
        # We read up to 1000 recent lines from auth.log
        logs = client.list_entries(log_name="auth", max_entries=1000)
    except Exception as e:
        return make_result(
            check_name="SSH Auth Failures",
            status=Status.ERROR,
            value=0,
            unit="count",
            diagnosis=f"Failed to read auth logs: {e}",
            recommendation="Verify the log file exists and is readable.",
            metric_type="logging.googleapis.com/user/ssh_failures",
        )

    # ── Analyze Logs ──────────────────────────────────────────────────────────
    total_failures = 0
    users_targeted = Counter()
    ips_attacking = Counter()

    for entry in logs:
        text = entry.get("text_payload", "")
        failure_info = parse_ssh_failure(text)
        
        if failure_info:
            total_failures += 1
            users_targeted[failure_info["user"]] += 1
            ips_attacking[failure_info["ip"]] += 1

    # ── Determine Status ──────────────────────────────────────────────────────
    if total_failures >= critical_threshold:
        status = Status.CRITICAL
    elif total_failures >= warning_threshold:
        status = Status.WARNING
    else:
        status = Status.OK

    # ── Build Diagnosis ───────────────────────────────────────────────────────
    if status == Status.OK:
        diagnosis = (
            f"SSH authentication failures are within normal limits "
            f"({total_failures} failures in the evaluated time window)."
        )
        recommendation = ""
    else:
        top_ip = ips_attacking.most_common(1)[0][0] if ips_attacking else "unknown"
        diagnosis = (
            f"High number of SSH authentication failures detected: {total_failures}. "
            f"The most active source IP is {top_ip}."
        )
        recommendation = "Review SSH configuration, disable password auth, or update firewall rules."

    # Format counters for the details dict
    top_users = [{"user": k, "count": v} for k, v in users_targeted.most_common(5)]
    top_ips = [{"ip": k, "count": v} for k, v in ips_attacking.most_common(5)]

    return make_result(
        check_name="SSH Auth Failures",
        status=status,
        value=total_failures,
        unit="count",
        diagnosis=diagnosis,
        recommendation=recommendation,
        details={
            "total_failures": total_failures,
            "top_users": top_users,
            "top_ips": top_ips,
            "lookback_minutes": lookback_minutes,
        },
        metric_type="logging.googleapis.com/user/ssh_failures",
    )
