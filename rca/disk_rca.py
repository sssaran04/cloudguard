"""
rca/disk_rca.py
─────────────────────────────────────────────────────────────────────────────
Phase 2 — Root Cause Analysis for Disk Nearly Full

WHAT THIS DOES:
    Takes the raw result from checks/disk_check.py and applies rule-based
    logic to identify WHY the disk is full and WHAT to do about it.

ROOT CAUSE CATEGORIES:
    1. Log accumulation    — Log files not rotated, filling the disk over time
    2. Temp file buildup   — Leftover temp files from crashed processes
    3. Archive/backup bloat — Large compressed files or database dumps
    4. Data growth         — Application data growing without cleanup policy
    5. No single dominant  — General disk growth, no obvious single cause
    6. Warning: watch      — Elevated but not critical, monitor trend

REAL GCP EQUIVALENT:
    In a real GCP incident, you'd:
    1. Get paged by Cloud Monitoring alert (disk > 85%)
    2. SSH into the VM
    3. Run: du -ah / --max-depth=3 | sort -rh | head -20
    4. Follow your runbook based on what you find
    Our RCA module automates steps 3 and 4.

INTERVIEW TALKING POINT:
    "The disk RCA looks at both the severity AND the type of files causing
     the issue. A disk full of log files needs log rotation. A disk full
     of temp files needs a cleanup cron job. A disk full of data needs
     a retention policy or a resize. The same metric (disk %) has three
     completely different root causes and remediation paths."
"""

import os
from checks.base import Status


def make_rca_result(
    root_cause: str,
    confidence: str,
    action_steps: list[str],
    gcp_runbook_equivalent: str = "",
) -> dict:
    """Build a standardized RCA result dict."""
    return {
        "root_cause":             root_cause,
        "confidence":             confidence,
        "action_steps":           action_steps,
        "gcp_runbook_equivalent": gcp_runbook_equivalent,
    }


# ─── RCA Rules ────────────────────────────────────────────────────────────────

def _rule_disk_ok(check_result: dict) -> dict | None:
    """Rule: Disk is within normal range. No issue."""
    if check_result.get("status") != Status.OK:
        return None
    return make_rca_result(
        root_cause="Disk usage is within normal operating range. No issue detected.",
        confidence="HIGH",
        action_steps=["No action required."],
    )


def _rule_log_file_accumulation(check_result: dict) -> dict | None:
    """
    Rule: Log files are the primary driver of disk usage.

    This is the most common cause on web servers: Nginx, application,
    and system logs accumulate over time without rotation.
    On GCP, Cloud Logging with a proper retention policy prevents this.
    """
    top_items = check_result.get("details", {}).get("top_large_items", [])
    if not top_items:
        return None

    log_items = [i for i in top_items if i["category"] == "log"]
    # Fire this rule if the majority of large items are log files
    if len(log_items) < 2 and (not log_items or log_items[0]["size_bytes"] < 100 * 1024 * 1024):
        return None

    total_log_size = sum(i["size_bytes"] for i in log_items)
    log_size_human = _bytes_to_human(total_log_size)

    return make_rca_result(
        root_cause=(
            f"Log file accumulation is the primary cause. "
            f"Found {len(log_items)} large log file(s) totaling {log_size_human}. "
            f"Logs are not being rotated or exported, causing disk to fill over time."
        ),
        confidence="HIGH",
        action_steps=[
            "1. Rotate logs immediately: 'logrotate -f /etc/logrotate.conf'",
            "2. Truncate the largest Nginx logs: 'truncate -s 0 /var/log/nginx/access.log'",
            "3. Check logrotate config: 'cat /etc/logrotate.d/nginx'",
            "4. Set up a logrotate cron job to run daily: 'crontab -e'",
            "5. On real GCP: configure a Cloud Logging export sink with a retention policy",
            "   so logs ship to Cloud Storage and are deleted from the VM automatically.",
        ],
        gcp_runbook_equivalent=(
            "Real GCP solution: Install and configure the Ops Agent so Nginx logs\n"
            "are forwarded to Cloud Logging. Set a 30-day retention policy.\n"
            "Command: gcloud logging sinks create nginx-sink \\\n"
            "  storage.googleapis.com/my-log-bucket \\\n"
            "  --log-filter='resource.type=gce_instance'"
        ),
    )


def _rule_temp_file_buildup(check_result: dict) -> dict | None:
    """
    Rule: Temp or cache files are taking up significant space.
    Usually caused by processes that crash before cleaning up.
    """
    top_items = check_result.get("details", {}).get("top_large_items", [])
    if not top_items:
        return None

    temp_items = [i for i in top_items if i["category"] == "temp"]
    if len(temp_items) < 2:
        return None

    total_temp = sum(i["size_bytes"] for i in temp_items)

    return make_rca_result(
        root_cause=(
            f"Temporary and cache file buildup is causing disk pressure. "
            f"Found {len(temp_items)} large temp/cache file(s) totaling "
            f"{_bytes_to_human(total_temp)}. "
            f"These are often left behind by crashed processes or package managers."
        ),
        confidence="HIGH",
        action_steps=[
            "1. Clear /tmp: 'rm -rf /tmp/*'",
            "2. Clear apt cache: 'apt-get clean && apt-get autoremove'",
            "3. Clear pip cache: 'pip cache purge'",
            "4. Find all temp files > 100MB: 'find / -name \"*.tmp\" -size +100M 2>/dev/null'",
            "5. Consider adding a tmpwatch/tmpreaper cron job to auto-clean /tmp.",
        ],
        gcp_runbook_equivalent=(
            "On GCP: use a startup script to clean /tmp on VM restart.\n"
            "Or add a Cloud Scheduler + Cloud Function to run cleanup daily."
        ),
    )


def _rule_archive_bloat(check_result: dict) -> dict | None:
    """
    Rule: Large archive or database backup files are the main space consumer.
    Common when backups are written to the VM disk instead of Cloud Storage.
    """
    top_items = check_result.get("details", {}).get("top_large_items", [])
    if not top_items:
        return None

    archive_items = [i for i in top_items if i["category"] in ("archive", "database")]
    if not archive_items:
        return None

    largest = archive_items[0]
    return make_rca_result(
        root_cause=(
            f"Large archive or database backup file(s) are consuming disk space. "
            f"Largest: '{os.path.basename(largest['path'])}' ({largest['size_human']}). "
            f"Backups should not be stored on the VM's boot disk."
        ),
        confidence="HIGH",
        action_steps=[
            f"1. Inspect the file: 'ls -lh {largest['path']}'",
            "2. If it's an old backup, delete it: 'rm <filepath>'",
            "3. Move future backups to Cloud Storage instead of local disk.",
            "4. Use gsutil to copy to GCS: 'gsutil cp <file> gs://my-backup-bucket/'",
            "5. Set up a Cloud Storage lifecycle rule to auto-delete old backups.",
        ],
        gcp_runbook_equivalent=(
            "Best practice: never store backups on VM boot disk.\n"
            "Use: gsutil cp /var/backup/*.sql gs://my-backup-bucket/\n"
            "Then: gcloud storage buckets update gs://my-backup-bucket \\\n"
            "  --lifecycle-file=lifecycle.json  (auto-delete after 30 days)"
        ),
    )


def _rule_general_disk_full(check_result: dict) -> dict | None:
    """
    Rule: Disk is full but no single category dominates.
    General growth without cleanup policy.
    """
    status = check_result.get("status")
    if status not in (Status.CRITICAL, Status.WARNING):
        return None

    disk_summary = check_result.get("details", {}).get("disk_summary", {})
    path = check_result.get("details", {}).get("path", "/")

    return make_rca_result(
        root_cause=(
            f"Disk is {check_result.get('value')}% full with no single dominant "
            f"file category. This indicates steady data growth without a cleanup "
            f"or archival policy. Free space: {disk_summary.get('free_human', 'unknown')}."
        ),
        confidence="MEDIUM",
        action_steps=[
            f"1. Find the biggest space consumers: 'du -sh {path}/* | sort -rh | head -20'",
            "2. Identify and remove stale data, old deployments, or unused images.",
            "3. Check Docker images: 'docker system prune' (if Docker is installed).",
            "4. Consider resizing the disk if all data is needed.",
            "5. On real GCP: resize the persistent disk with zero downtime:",
            "   gcloud compute disks resize web-server-01 --size=100GB --zone=us-central1-a",
            "   Then: sudo resize2fs /dev/sda1  (inside the VM)",
        ],
        gcp_runbook_equivalent=(
            "GCP disk resize (zero downtime):\n"
            "gcloud compute disks resize web-server-01 \\\n"
            "  --size=100GB --zone=us-central1-a\n"
            "Then inside the VM:\n"
            "sudo growpart /dev/sda 1\n"
            "sudo resize2fs /dev/sda1"
        ),
    )


# ─── RCA Engine ───────────────────────────────────────────────────────────────
_DISK_RULES = [
    _rule_disk_ok,
    _rule_log_file_accumulation,   # Most specific: log files
    _rule_temp_file_buildup,       # Temp/cache files
    _rule_archive_bloat,           # Backups and archives
    _rule_general_disk_full,       # Catch-all for any elevated state
]


def analyze(check_result: dict) -> dict:
    """
    Run all disk RCA rules against a disk_check result.

    Args:
        check_result: The dict returned by checks.disk_check.run_check()

    Returns:
        dict: RCA result from make_rca_result().
    """
    for rule in _DISK_RULES:
        result = rule(check_result)
        if result is not None:
            return result

    # Fallback
    return make_rca_result(
        root_cause=f"Disk usage is {check_result.get('value')}% but cause undetermined.",
        confidence="LOW",
        action_steps=["Manually investigate with 'df -h' and 'du -sh /*' inside the VM."],
        gcp_runbook_equivalent="gcloud compute ssh web-server-01 -- 'df -h && du -sh /*'",
    )


def _bytes_to_human(size_bytes: int) -> str:
    """Convert bytes to human-readable string."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"
