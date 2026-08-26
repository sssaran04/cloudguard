"""
checks/disk_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 2 — Disk Nearly Full Health Check

WHAT THIS DOES:
    1. Asks the (simulated) Cloud Monitoring client for disk usage %
    2. If above threshold, walks the filesystem to find the largest
       files and directories contributing to usage
    3. Categorizes large files by type (logs, data, temp, other)
    4. Returns a standardized result dict (see checks/base.py)

REAL GCP EQUIVALENT:
    On real GCP, you would:
    a) Query Cloud Monitoring for the metric:
           agent.googleapis.com/disk/percent_used
       (reported by the Ops Agent installed on the VM)
    b) SSH into the VM and run:
           df -h          → disk usage by filesystem
           du -sh /*      → space used by top-level directories
           du -ah / | sort -rh | head -20  → top 20 largest files
    Here, steps (a) and (b) both happen locally:
    (a) → SimulatedMonitoringClient (backed by psutil.disk_usage)
    (b) → os.walk() + os.path.getsize()

INTERVIEW TALKING POINT:
    "The disk check mirrors what you'd do manually on a GCP VM —
     first check the alert (Cloud Monitoring), then SSH in and run
     'du' to find the offenders. The difference is we automate both
     steps and package the result in a structured format for the
     dashboard and report generator."
"""

import os
import sys
import psutil
from typing import Optional

from gcp_sim import monitoring_client
from checks.base import make_result, Status


# ─── Configuration ────────────────────────────────────────────────────────────
DEFAULT_DISK_THRESHOLD_WARNING  = 75.0   # % — enter WARNING above this
DEFAULT_DISK_THRESHOLD_CRITICAL = 85.0   # % — enter CRITICAL above this
TOP_N_ITEMS = 10                          # how many large items to report
MAX_SCAN_DEPTH = 3                        # max directory depth to walk
# File extensions that indicate log files — key for RCA categorization
LOG_EXTENSIONS = {".log", ".log.gz", ".log.1", ".gz"}
# File extensions that indicate temp/cache files
TEMP_EXTENSIONS = {".tmp", ".temp", ".cache", ".bak", ".swp"}


def get_disk_path() -> str:
    """
    Return the filesystem path to check for disk usage.

    On Linux (Docker container): check root '/'
    On Windows (local dev): check the drive where the project lives

    REAL GCP EQUIVALENT:
        On a GCP VM you'd always check '/' (root filesystem).
        The Ops Agent reports disk usage per mount point.
    """
    if sys.platform == "win32":
        # Get the drive letter of the current working directory
        # e.g., 'C:\\Users\\...' → 'C:\\'
        return os.path.splitdrive(os.getcwd())[0] + "\\"
    return "/"


def get_top_large_items(
    path: str,
    n: int = TOP_N_ITEMS,
    max_depth: int = MAX_SCAN_DEPTH
) -> list[dict]:
    """
    Walk the filesystem under 'path' and return the N largest files/directories.

    REAL GCP EQUIVALENT:
        SSH into the VM and run:
            du -ah <path> --max-depth=3 | sort -rh | head -20
        This function does the same thing in Python.

    Args:
        path:      Root path to scan. Defaults to '/' on Linux, drive root on Windows.
        n:         Number of top items to return.
        max_depth: How many directory levels deep to scan. Kept small for speed.

    Returns:
        List of dicts sorted by size descending, each containing:
            path, size_bytes, size_human, type (file/directory), category
    """
    items = []

    # Walk the directory tree up to max_depth levels
    root_depth = path.rstrip(os.sep).count(os.sep)

    try:
        for dirpath, dirnames, filenames in os.walk(path, topdown=True, onerror=None):
            # Calculate current depth relative to root
            current_depth = dirpath.count(os.sep) - root_depth

            # Stop recursing past max_depth
            if current_depth >= max_depth:
                dirnames.clear()  # Tells os.walk not to recurse further
                continue

            # Measure each file in this directory
            for filename in filenames:
                filepath = os.path.join(dirpath, filename)
                try:
                    size = os.path.getsize(filepath)
                    items.append({
                        "path":       filepath,
                        "size_bytes": size,
                        "size_human": _bytes_to_human(size),
                        "type":       "file",
                        "category":   _categorize_file(filename),
                    })
                except (OSError, PermissionError):
                    # Can't stat the file — skip it (common for system files)
                    continue

            # Also measure each subdirectory's total size at this level
            for dirname in list(dirnames):
                subdir = os.path.join(dirpath, dirname)
                try:
                    dir_size = _get_dir_size(subdir)
                    items.append({
                        "path":       subdir,
                        "size_bytes": dir_size,
                        "size_human": _bytes_to_human(dir_size),
                        "type":       "directory",
                        "category":   "directory",
                    })
                except (OSError, PermissionError):
                    continue

    except (PermissionError, OSError):
        # Can't access the root path — return empty
        pass

    # Sort by size descending and return top N
    items.sort(key=lambda x: x["size_bytes"], reverse=True)
    return items[:n]


def _get_dir_size(path: str) -> int:
    """
    Calculate the total size of all files in a directory tree.
    Real equivalent: du -sb <path>
    """
    total = 0
    try:
        for dirpath, _, filenames in os.walk(path, onerror=None):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                try:
                    total += os.path.getsize(fp)
                except (OSError, PermissionError):
                    continue
    except (OSError, PermissionError):
        pass
    return total


def _bytes_to_human(size_bytes: int) -> str:
    """
    Convert bytes to a human-readable string.
    Real equivalent: what 'df -h' and 'du -sh' display.
    Examples: 1073741824 → '1.0 GB', 524288 → '512.0 KB'
    """
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024.0:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.1f} PB"


def _categorize_file(filename: str) -> str:
    """
    Categorize a file by its extension for RCA purposes.
    Knowing the file TYPE helps the RCA module give better advice.
    """
    name_lower = filename.lower()
    ext = os.path.splitext(name_lower)[1]

    if name_lower.endswith(".tar.gz") or name_lower.endswith(".tar.bz2"):
        return "archive"

    if ext in {".tar", ".zip", ".7z", ".rar", ".bz2"} or (ext == ".gz" and "log" not in name_lower):
        return "archive"

    if ext in LOG_EXTENSIONS or "log" in name_lower:
        return "log"
    if ext in TEMP_EXTENSIONS or "tmp" in name_lower or "temp" in name_lower:
        return "temp"
    if ext in {".sql", ".db", ".sqlite", ".dump"}:
        return "database"
    if ext in {".mp4", ".mkv", ".avi", ".mov", ".iso"}:
        return "media"
    return "other"


def get_disk_summary(path: str) -> dict:
    """
    Return a summary of disk usage for the given path using psutil.

    REAL GCP EQUIVALENT:
        df -h <path>
        Cloud Monitoring metric: agent.googleapis.com/disk/percent_used

    Returns:
        dict with total, used, free in bytes and human-readable strings.
    """
    usage = psutil.disk_usage(path)
    return {
        "total_bytes":  usage.total,
        "used_bytes":   usage.used,
        "free_bytes":   usage.free,
        "total_human":  _bytes_to_human(usage.total),
        "used_human":   _bytes_to_human(usage.used),
        "free_human":   _bytes_to_human(usage.free),
        "percent_used": usage.percent,
    }


def run_check(
    warning_threshold:  float = DEFAULT_DISK_THRESHOLD_WARNING,
    critical_threshold: float = DEFAULT_DISK_THRESHOLD_CRITICAL,
    path: Optional[str] = None,
    client=None,
) -> dict:
    """
    Run the Disk Nearly Full health check.

    Flow:
        1. Query simulated Cloud Monitoring for disk usage %
        2. Determine status (OK / WARNING / CRITICAL)
        3. If not OK, walk filesystem to find largest files/directories
        4. Build and return a standardized result

    Args:
        warning_threshold:  Disk % above which status becomes WARNING.
        critical_threshold: Disk % above which status becomes CRITICAL.
        path:               Filesystem path to check. Auto-detected if None.
        client:             Optional pre-built monitoring client (for testing).

    Returns:
        dict: Standardized result from checks.base.make_result()
    """
    # ── Step 1: Determine path ─────────────────────────────────────────────────
    check_path = path or get_disk_path()

    # ── Step 2: Get the monitoring client ─────────────────────────────────────
    # REAL GCP SWAP POINT: get_client() would return a real monitoring_v3 client.
    if client is None:
        client = monitoring_client.get_client()

    # ── Step 3: Query disk usage ───────────────────────────────────────────────
    try:
        disk_data = client.get_disk_usage(path=check_path)
        disk_percent = disk_data["points"][0]["value"]["double_value"]
    except (KeyError, IndexError, Exception) as e:
        return make_result(
            check_name="Disk Nearly Full",
            status=Status.ERROR,
            value=None,
            unit="percent",
            diagnosis=f"Failed to read disk metrics for path '{check_path}': {e}",
            recommendation="Check that the monitoring client and disk path are correct.",
            metric_type="agent.googleapis.com/disk/percent_used",
        )

    # ── Step 4: Determine status ───────────────────────────────────────────────
    if disk_percent >= critical_threshold:
        status = Status.CRITICAL
    elif disk_percent >= warning_threshold:
        status = Status.WARNING
    else:
        status = Status.OK

    # ── Step 5: Get disk summary and large files (only when elevated) ─────────
    disk_summary = get_disk_summary(check_path)
    top_items = []
    if status != Status.OK:
        top_items = get_top_large_items(check_path, n=TOP_N_ITEMS)

    # ── Step 6: Build diagnosis and recommendation ─────────────────────────────
    diagnosis, recommendation = _build_diagnosis(
        disk_percent, status, disk_summary, top_items,
        critical_threshold, warning_threshold, check_path
    )

    # ── Step 7: Return standardized result ────────────────────────────────────
    return make_result(
        check_name="Disk Nearly Full",
        status=status,
        value=round(disk_percent, 1),
        unit="percent",
        diagnosis=diagnosis,
        recommendation=recommendation,
        details={
            "path":               check_path,
            "disk_summary":       disk_summary,
            "top_large_items":    top_items,
            "warning_threshold":  warning_threshold,
            "critical_threshold": critical_threshold,
        },
        metric_type="agent.googleapis.com/disk/percent_used",
    )


def _build_diagnosis(
    disk_percent: float,
    status: str,
    disk_summary: dict,
    top_items: list,
    critical_threshold: float,
    warning_threshold: float,
    path: str,
) -> tuple[str, str]:
    """Produce plain-English diagnosis and recommendation strings."""

    if status == Status.OK:
        diagnosis = (
            f"Disk usage is normal at {disk_percent:.1f}% "
            f"({disk_summary['used_human']} used of {disk_summary['total_human']} total, "
            f"{disk_summary['free_human']} free). No action required."
        )
        return diagnosis, ""

    # Build the top item summary
    top_item_text = ""
    if top_items:
        top = top_items[0]
        top_item_text = (
            f" Largest item found: '{os.path.basename(top['path'])}' "
            f"({top['size_human']}, {top['category']})."
        )

    if status == Status.CRITICAL:
        diagnosis = (
            f"Disk usage is critically high at {disk_percent:.1f}% "
            f"(threshold: {critical_threshold:.0f}%). "
            f"{disk_summary['used_human']} used of {disk_summary['total_human']}, "
            f"only {disk_summary['free_human']} remaining. "
            f"The VM may stop accepting writes, causing service failures."
            f"{top_item_text}"
        )
    else:
        diagnosis = (
            f"Disk usage is elevated at {disk_percent:.1f}% "
            f"(warning threshold: {warning_threshold:.0f}%). "
            f"{disk_summary['used_human']} used of {disk_summary['total_human']}, "
            f"{disk_summary['free_human']} free. Monitor for further increase."
            f"{top_item_text}"
        )

    # Count categories in top items
    log_items  = [i for i in top_items if i["category"] == "log"]
    temp_items = [i for i in top_items if i["category"] == "temp"]

    if log_items:
        recommendation = (
            f"Found {len(log_items)} large log file(s). "
            f"Recommended actions: "
            f"(1) Rotate logs: 'logrotate -f /etc/logrotate.conf' inside the VM. "
            f"(2) Clear old Nginx logs: 'truncate -s 0 /var/log/nginx/access.log'. "
            f"(3) On real GCP: configure Cloud Logging log retention policy. "
            f"(4) Set up logrotate cron job to prevent recurrence."
        )
    elif temp_items:
        recommendation = (
            f"Found {len(temp_items)} large temp/cache file(s). "
            f"Recommended actions: "
            f"(1) Clear temp files: 'rm -rf /tmp/*'. "
            f"(2) Clear apt cache: 'apt-get clean'. "
            f"(3) Find large files: 'find / -size +100M -type f 2>/dev/null'."
        )
    else:
        recommendation = (
            f"Disk is nearly full. Recommended actions: "
            f"(1) Find largest directories: 'du -sh /* | sort -rh | head -20'. "
            f"(2) Remove unused packages: 'apt-get autoremove'. "
            f"(3) On real GCP: consider resizing the persistent disk: "
            f"'gcloud compute disks resize web-server-01 --size=100GB --zone=us-central1-a'."
        )

    return diagnosis, recommendation
