"""
rca/cpu_rca.py
─────────────────────────────────────────────────────────────────────────────
Phase 1 — Root Cause Analysis for High CPU

WHAT THIS DOES:
    Takes the raw result from checks/cpu_check.py and applies a set of
    rule-based logic to determine *why* CPU is high and *what to do*.

    RCA = Root Cause Analysis. It's the "why" layer on top of the "what"
    that the check layer detects.

REAL GCP EQUIVALENT:
    In GCP, you'd use Cloud Monitoring's Alerting Policies with conditions
    and notification channels. In a mature setup, you might also use
    Cloud Workflows or Cloud Functions to trigger automated runbooks.
    Our RCA module is a simplified, code-based version of a runbook.

HOW THE RULES WORK:
    Each rule is a function that takes the check result and returns a
    "cause" string if its condition matches, or None if it doesn't apply.
    We run them in priority order and stop at the first match.
    This is a simple but readable form of a rule engine.

INTERVIEW TALKING POINT:
    "The RCA layer separates detection from diagnosis. The check says
     'CPU is at 94%.' The RCA says 'here's why and what to do.'
     In production you'd implement this as Cloud Monitoring alert policies
     with automated runbooks triggered via Cloud Functions or Workflows."
"""

from checks.base import Status


# ─── RCA Result Structure ─────────────────────────────────────────────────────

def make_rca_result(
    root_cause: str,
    confidence: str,
    action_steps: list[str],
    gcp_runbook_equivalent: str = "",
) -> dict:
    """
    Build a standardized RCA result.

    Args:
        root_cause:               Plain-English statement of what caused the issue.
        confidence:               "HIGH", "MEDIUM", or "LOW" — how certain we are.
        action_steps:             Ordered list of steps to resolve the issue.
        gcp_runbook_equivalent:   What a real GCP runbook or command would do here.

    Returns:
        dict: RCA result consumed by the report generator and dashboard.
    """
    return {
        "root_cause":               root_cause,
        "confidence":               confidence,
        "action_steps":             action_steps,
        "gcp_runbook_equivalent":   gcp_runbook_equivalent,
    }


# ─── RCA Rules ────────────────────────────────────────────────────────────────
# Each function below is one rule. It receives the full check result dict
# and returns an rca_result dict if the rule fires, or None if it doesn't.
# Rules are evaluated in order; first match wins.

def _rule_single_process_dominant(check_result: dict) -> dict | None:
    """
    Rule: One process is consuming the majority of CPU (>60% of total CPU).

    This is the most common cause of sudden CPU spikes:
    a runaway script, an infinite loop, or a stuck worker process.
    """
    top_processes = check_result.get("details", {}).get("top_processes", [])
    if not top_processes:
        return None

    top = top_processes[0]
    # If the top process is using more than 60% CPU, it's clearly dominant
    if top["cpu_percent"] < 60.0:
        return None

    return make_rca_result(
        root_cause=(
            f"A single process is consuming a dominant share of CPU. "
            f"'{top['name']}' (PID {top['pid']}) is using {top['cpu_percent']}% CPU, "
            f"which strongly suggests a runaway loop, stuck thread, or "
            f"misconfigured worker."
        ),
        confidence="HIGH",
        action_steps=[
            f"1. Inspect the process: run 'ps aux | grep {top['pid']}' inside the VM.",
            f"2. Check if it should be using this much CPU (is it a legitimate task?).",
            f"3. If it's a stuck/runaway process, restart it: 'kill -15 {top['pid']}'.",
            f"4. If it's a service (like nginx or python app), use: 'systemctl restart <service-name>'.",
            f"5. Check application logs for errors that might explain the spike.",
        ],
        gcp_runbook_equivalent=(
            f"SSH into the VM: gcloud compute ssh web-server-01 --zone=us-central1-a\n"
            f"Then run: top -p {top['pid']} OR journalctl -u <service> -n 50"
        ),
    )


def _rule_many_processes_competing(check_result: dict) -> dict | None:
    """
    Rule: CPU is high but no single dominant process — many processes each
    taking a small share. This suggests overload, not a bug.
    """
    top_processes = check_result.get("details", {}).get("top_processes", [])
    if not top_processes:
        return None

    # If the top process is using less than 30%, load is spread out
    top_cpu = top_processes[0]["cpu_percent"] if top_processes else 0
    cpu_percent = check_result.get("value", 0)

    if cpu_percent < 75 or top_cpu >= 30:
        return None

    return make_rca_result(
        root_cause=(
            f"CPU load is distributed across many processes with no single dominant offender. "
            f"The VM is experiencing general overload — it may need more capacity or "
            f"the workload may need to be distributed."
        ),
        confidence="MEDIUM",
        action_steps=[
            "1. Run 'top' inside the VM to see the full process list.",
            "2. Count how many CPU-heavy processes are running simultaneously.",
            "3. Consider scaling up the VM machine type (e2-medium → e2-standard-4).",
            "4. Consider distributing the workload across multiple VMs behind a load balancer.",
            "5. If it's a web server, check for a traffic spike in the access logs.",
        ],
        gcp_runbook_equivalent=(
            "Scale the VM: gcloud compute instances set-machine-type web-server-01 "
            "--machine-type=e2-standard-4 --zone=us-central1-a\n"
            "Or create a Managed Instance Group with autoscaling."
        ),
    )


def _rule_cpu_warning_watch(check_result: dict) -> dict | None:
    """
    Rule: CPU is in WARNING state (elevated but not critical yet).
    Recommend watching, not acting.
    """
    if check_result.get("status") != Status.WARNING:
        return None

    cpu_percent = check_result.get("value", 0)

    return make_rca_result(
        root_cause=(
            f"CPU usage is elevated at {cpu_percent}% but has not crossed the "
            f"critical threshold. This may be a temporary spike (e.g., a cron job, "
            f"a software update, or a burst of web traffic)."
        ),
        confidence="LOW",
        action_steps=[
            "1. Monitor CPU over the next few minutes to see if it resolves itself.",
            "2. Check if any cron jobs or scheduled tasks are running right now.",
            "3. Look at Nginx access logs for a sudden traffic spike.",
            "4. If CPU continues rising, escalate to CRITICAL response.",
        ],
        gcp_runbook_equivalent=(
            "Set a Cloud Monitoring alert: "
            "If CPU > 90% for 5 minutes → notify via email or PagerDuty."
        ),
    )


def _rule_cpu_ok_no_action(check_result: dict) -> dict | None:
    """
    Rule: CPU is fine. No action needed. Return a clean-bill-of-health RCA.
    """
    if check_result.get("status") != Status.OK:
        return None

    return make_rca_result(
        root_cause="CPU usage is within normal operating range. No issue detected.",
        confidence="HIGH",
        action_steps=["No action required."],
        gcp_runbook_equivalent="",
    )


# ─── RCA Engine for CPU ────────────────────────────────────────────────────────

# Rules in priority order — first matching rule wins.
_CPU_RULES = [
    _rule_cpu_ok_no_action,           # Check "all clear" first
    _rule_single_process_dominant,    # Most actionable: one culprit
    _rule_many_processes_competing,   # Distributed overload
    _rule_cpu_warning_watch,          # Warning: watch and wait
]


def analyze(check_result: dict) -> dict:
    """
    Run all CPU RCA rules against a cpu_check result.

    Args:
        check_result: The dict returned by checks.cpu_check.run_check()

    Returns:
        dict: RCA result from make_rca_result(), or a fallback if no rule fires.
    """
    for rule in _CPU_RULES:
        result = rule(check_result)
        if result is not None:
            return result

    # Fallback: no rule matched (shouldn't happen, but be safe)
    return make_rca_result(
        root_cause=(
            f"CPU usage is {check_result.get('value')}% but the specific cause "
            f"could not be determined automatically."
        ),
        confidence="LOW",
        action_steps=[
            "Manually investigate using 'top' or 'htop' inside the VM.",
        ],
        gcp_runbook_equivalent="gcloud compute ssh web-server-01 -- 'top -b -n 1'",
    )
