"""
rca/ssh_auth_rca.py
─────────────────────────────────────────────────────────────────────────────
Phase 4 — Root Cause Analysis for SSH Auth Failures

WHAT THIS DOES:
    Takes the raw result from checks/ssh_auth_check.py and applies rule-based
    logic to identify the nature of the SSH failures.

ROOT CAUSE CATEGORIES:
    1. Single IP Brute Force: One IP causing many failures.
    2. Distributed Brute Force (Botnet): Many IPs causing failures.
    3. User Typo / Script Misconfig: One user account failing from a trusted IP.
"""

from checks.base import Status

def make_rca_result(
    root_cause: str,
    confidence: str,
    action_steps: list[str],
    gcp_runbook_equivalent: str = "",
) -> dict:
    return {
        "root_cause":             root_cause,
        "confidence":             confidence,
        "action_steps":           action_steps,
        "gcp_runbook_equivalent": gcp_runbook_equivalent,
    }


def _rule_ssh_ok(check_result: dict) -> dict | None:
    if check_result.get("status") == Status.OK:
        return make_rca_result(
            root_cause="SSH authentication failures are within normal background noise.",
            confidence="HIGH",
            action_steps=["No action required."],
        )
    return None


def _rule_single_ip_brute_force(check_result: dict) -> dict | None:
    details = check_result.get("details", {})
    top_ips = details.get("top_ips", [])
    total_failures = details.get("total_failures", 0)

    if not top_ips:
        return None

    top_ip = top_ips[0]
    # If the top IP accounts for > 70% of all failures, and it's a WARNING/CRITICAL
    if top_ip["count"] > (total_failures * 0.70):
        return make_rca_result(
            root_cause=(
                f"Targeted Brute Force Attack. A single IP address ({top_ip['ip']}) "
                f"is responsible for {top_ip['count']} of the {total_failures} recent "
                f"SSH login failures."
            ),
            confidence="HIGH",
            action_steps=[
                f"1. Block the attacking IP in the firewall: 'sudo ufw deny from {top_ip['ip']}'.",
                "2. Ensure SSH password authentication is disabled in /etc/ssh/sshd_config (PasswordAuthentication no).",
                "3. Consider moving SSH to a non-standard port or installing fail2ban.",
            ],
            gcp_runbook_equivalent=(
                "On GCP: Create a VPC Firewall rule to block the attacking IP:\n"
                f"gcloud compute firewall-rules create block-ssh-attacker \\\n"
                f"  --direction=INGRESS --priority=1000 --network=default \\\n"
                f"  --action=DENY --rules=tcp:22 --source-ranges={top_ip['ip']}"
            ),
        )
    return None


def _rule_distributed_brute_force(check_result: dict) -> dict | None:
    details = check_result.get("details", {})
    top_ips = details.get("top_ips", [])

    if len(top_ips) > 3:
        return make_rca_result(
            root_cause=(
                "Distributed Brute Force Attack. Multiple different IP addresses "
                "are attempting to guess SSH credentials simultaneously, likely a botnet."
            ),
            confidence="MEDIUM",
            action_steps=[
                "1. Restrict SSH access to known corporate IP ranges only.",
                "2. Ensure SSH password authentication is strictly disabled.",
                "3. Configure fail2ban if public SSH access must remain open.",
            ],
            gcp_runbook_equivalent=(
                "On GCP: Use Identity-Aware Proxy (IAP) for TCP forwarding instead of public IP access:\n"
                "1. Remove public IP from the VM.\n"
                "2. Create firewall rule allowing 35.235.240.0/20 (IAP subnet) on port 22.\n"
                "3. Connect using: gcloud compute ssh my-instance --tunnel-through-iap"
            ),
        )
    return None


def _rule_general_failures(check_result: dict) -> dict | None:
    status = check_result.get("status")
    if status in (Status.WARNING, Status.CRITICAL):
        return make_rca_result(
            root_cause="Elevated SSH login failures detected from undetermined sources.",
            confidence="LOW",
            action_steps=["Review /var/log/auth.log manually for patterns."],
            gcp_runbook_equivalent="Query Cloud Logging: logName=\"syslog\" jsonPayload.message:\"sshd\"",
        )
    return None


_SSH_RULES = [
    _rule_ssh_ok,
    _rule_single_ip_brute_force,
    _rule_distributed_brute_force,
    _rule_general_failures,
]


def analyze(check_result: dict) -> dict:
    """Run all SSH RCA rules against a check result."""
    for rule in _SSH_RULES:
        result = rule(check_result)
        if result is not None:
            return result

    return make_rca_result(
        root_cause="Unknown error pattern in SSH logs.",
        confidence="LOW",
        action_steps=["Investigate logs manually."],
    )
