"""
checks/cpu_check.py
─────────────────────────────────────────────────────────────────────────────
Phase 1 — High CPU Detection Health Check

WHAT THIS DOES:
    1. Asks the (simulated) Cloud Monitoring client for current CPU usage
    2. If above the threshold, uses psutil to find the top CPU-consuming processes
    3. Returns a standardized result dict (see checks/base.py)

REAL GCP EQUIVALENT:
    On real GCP, you would:
    a) Query Cloud Monitoring for the metric:
           compute.googleapis.com/instance/cpu/utilization
    b) If the metric triggers an alert, SSH into the VM and run:
           ps aux --sort=-%cpu | head -10
       OR query the Cloud Monitoring agent's process metrics.
    Here, steps (a) and (b) both happen locally:
    (a) → our SimulatedMonitoringClient (backed by psutil)
    (b) → psutil.process_iter() directly

INTERVIEW TALKING POINT:
    "The CPU check calls the monitoring client the same way it would against
     real Cloud Monitoring. The only difference is that our client reads
     from psutil instead of making an HTTP request to GCP's Monitoring API.
     The check code itself doesn't know or care which one it's talking to."
"""

import psutil
from typing import Optional

from gcp_sim import monitoring_client
from checks.base import make_result, Status


# ─── Configuration ────────────────────────────────────────────────────────────
# These match the thresholds you'd set in a real GCP Monitoring AlertPolicy.
# Real GCP: AlertPolicy.conditions[].conditionThreshold.thresholdValue

DEFAULT_CPU_THRESHOLD_WARNING  = 75.0   # % — enter WARNING state above this
DEFAULT_CPU_THRESHOLD_CRITICAL = 90.0   # % — enter CRITICAL state above this
TOP_N_PROCESSES = 5                     # how many top processes to report


def get_top_cpu_processes(n: int = TOP_N_PROCESSES) -> list[dict]:
    """
    Return the top N processes sorted by CPU usage, highest first.

    REAL GCP EQUIVALENT:
        On a real VM, you'd run:  ps aux --sort=-%cpu | head -N
        Or query the Cloud Monitoring agent's process metrics:
            agent.googleapis.com/processes/count_by_state
        Here we use psutil.process_iter() directly.

    Args:
        n: Number of top processes to return.

    Returns:
        List of dicts, each containing pid, name, cpu_percent, memory_percent.
    """
    processes = []

    # psutil.process_iter() walks all running processes.
    # We ask for just the attributes we need — faster than fetching everything.
    for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status"]):
        try:
            info = proc.info
            # Skip processes with 0% CPU to keep the list meaningful
            # (on a lightly loaded system, most processes will be 0%)
            processes.append({
                "pid":            info["pid"],
                "name":           info["name"] or "unknown",
                "cpu_percent":    round(info["cpu_percent"] or 0.0, 1),
                "memory_percent": round(info["memory_percent"] or 0.0, 1),
                "status":         info["status"] or "unknown",
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            # Process died between iteration steps, or we don't have permission.
            # This is normal — just skip it.
            continue

    # Sort by CPU usage descending, take the top N
    processes.sort(key=lambda p: p["cpu_percent"], reverse=True)
    return processes[:n]


def run_check(
    warning_threshold:  float = DEFAULT_CPU_THRESHOLD_WARNING,
    critical_threshold: float = DEFAULT_CPU_THRESHOLD_CRITICAL,
    client=None,
) -> dict:
    """
    Run the High CPU Detection health check.

    Flow:
        1. Query simulated Cloud Monitoring for CPU usage
        2. Determine status (OK / WARNING / CRITICAL)
        3. If not OK, fetch top processes to identify the culprit
        4. Build and return a standardized result

    Args:
        warning_threshold:  CPU % above which status becomes WARNING.
        critical_threshold: CPU % above which status becomes CRITICAL.
        client:             Optional pre-built monitoring client (for testing).
                            If None, a new SimulatedMonitoringClient is created.

    Returns:
        dict: Standardized result from checks.base.make_result()
    """
    # ── Step 1: Get the monitoring client ─────────────────────────────────────
    # We accept an optional client so tests can inject a mock.
    # In production use, get_client() returns the SimulatedMonitoringClient.
    # REAL GCP SWAP POINT: get_client() would return a real monitoring_v3 client.
    if client is None:
        client = monitoring_client.get_client()

    # ── Step 2: Query CPU usage ────────────────────────────────────────────────
    # This call looks identical to what you'd make against the real Cloud Monitoring SDK.
    # The return value is a TimeSeries-shaped dict (see gcp_sim/monitoring_client.py).
    try:
        cpu_data = client.get_cpu_usage(interval_seconds=1.0)
        cpu_percent = cpu_data["points"][0]["value"]["double_value"]
    except (KeyError, IndexError, Exception) as e:
        # If the monitoring client fails for any reason, return an ERROR result.
        return make_result(
            check_name="High CPU Detection",
            status=Status.ERROR,
            value=None,
            unit="percent",
            diagnosis=f"Failed to read CPU metrics: {e}",
            recommendation="Check that the monitoring client is working correctly.",
            metric_type="compute.googleapis.com/instance/cpu/utilization",
        )

    # ── Step 3: Determine status ───────────────────────────────────────────────
    if cpu_percent >= critical_threshold:
        status = Status.CRITICAL
    elif cpu_percent >= warning_threshold:
        status = Status.WARNING
    else:
        status = Status.OK

    # ── Step 4: Get top processes (only needed if CPU is elevated) ────────────
    top_processes = []
    if status != Status.OK:
        top_processes = get_top_cpu_processes(n=TOP_N_PROCESSES)

    # ── Step 5: Build diagnosis and recommendation ─────────────────────────────
    diagnosis, recommendation = _build_diagnosis(
        cpu_percent, status, top_processes, critical_threshold, warning_threshold
    )

    # ── Step 6: Return standardized result ────────────────────────────────────
    return make_result(
        check_name="High CPU Detection",
        status=status,
        value=round(cpu_percent, 1),
        unit="percent",
        diagnosis=diagnosis,
        recommendation=recommendation,
        details={
            "top_processes":        top_processes,
            "warning_threshold":    warning_threshold,
            "critical_threshold":   critical_threshold,
        },
        metric_type="compute.googleapis.com/instance/cpu/utilization",
    )


def _build_diagnosis(
    cpu_percent: float,
    status: str,
    top_processes: list,
    critical_threshold: float,
    warning_threshold: float,
) -> tuple[str, str]:
    """
    Produce plain-English diagnosis and recommendation strings.

    These are what appear in the dashboard and incident report.
    Keeping this logic in its own function makes it easy to unit-test.

    Returns:
        tuple: (diagnosis string, recommendation string)
    """
    if status == Status.OK:
        diagnosis = (
            f"CPU usage is normal at {cpu_percent:.1f}%. "
            f"No action required."
        )
        recommendation = ""
        return diagnosis, recommendation

    # Identify the top offender (the process using the most CPU)
    top_offender = top_processes[0] if top_processes else None

    if status == Status.CRITICAL:
        diagnosis = (
            f"CPU usage is critically high at {cpu_percent:.1f}% "
            f"(threshold: {critical_threshold:.0f}%). "
            f"The VM is under severe CPU pressure and may become unresponsive."
        )
    else:  # WARNING
        diagnosis = (
            f"CPU usage is elevated at {cpu_percent:.1f}% "
            f"(warning threshold: {warning_threshold:.0f}%). "
            f"Monitor for further increase."
        )

    # Add the top offender to the diagnosis
    if top_offender and top_offender["cpu_percent"] > 0:
        diagnosis += (
            f" Top CPU consumer: '{top_offender['name']}' "
            f"(PID {top_offender['pid']}, {top_offender['cpu_percent']}% CPU)."
        )
        recommendation = (
            f"Investigate process '{top_offender['name']}' (PID {top_offender['pid']}). "
            f"If it is a runaway or stuck process, consider restarting it. "
            f"On a real GCP VM: SSH in → run 'top' or 'ps aux --sort=-%cpu' → "
            f"kill the offending process or restart the service."
        )
    else:
        recommendation = (
            f"CPU is high but no single dominant process found. "
            f"This may indicate many small processes competing for CPU. "
            f"Run 'top' inside the VM to investigate."
        )

    return diagnosis, recommendation
