"""
rca/nginx_rca.py
─────────────────────────────────────────────────────────────────────────────
Phase 3 — Root Cause Analysis for Nginx Errors

WHAT THIS DOES:
    Takes the raw result from checks/nginx_check.py and applies rule-based
    logic to identify WHY Nginx is returning errors.

ROOT CAUSE CATEGORIES:
    1. 502 Bad Gateway / 504 Gateway Timeout -> Upstream app is down or slow.
    2. 500 Internal Server Error -> App crashing or syntax error in config.
    3. 503 Service Unavailable -> Server overload or maintenance mode.
    4. 403 Forbidden -> Permissions issue or WAF block.
    5. 429 Too Many Requests -> Rate limiting triggered.
    6. General 5xx -> Generic server failure.

REAL GCP EQUIVALENT:
    In GCP, Cloud Monitoring creates alerts based on log metrics.
    When an alert fires, you check Cloud Logging to see the specific HTTP
    status codes. If you see 502s, you know the GCP Load Balancer can't
    reach your backend instances (e.g., the instance group is unhealthy).
    Our RCA automates this diagnosis.
"""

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

def _rule_nginx_ok(check_result: dict) -> dict | None:
    """Rule: Nginx error rate is normal."""
    if check_result.get("status") == Status.OK:
        return make_rca_result(
            root_cause="Nginx 5xx error rate is within normal operating range.",
            confidence="HIGH",
            action_steps=["No action required."],
        )
    return None


def _get_dominant_error_code(check_result: dict, min_count: int = 1, server_errors_only: bool = True) -> int | None:
    """Helper: Return the most frequent error code if it meets the minimum count."""
    top_errors = check_result.get("details", {}).get("top_error_codes", [])
    
    if server_errors_only:
        errors = [e for e in top_errors if e["code"] >= 500]
    else:
        errors = [e for e in top_errors]
        
    if not errors:
        return None
    top = errors[0]
    if top["count"] >= min_count:
        return top["code"]
    return None


def _rule_bad_gateway(check_result: dict) -> dict | None:
    """Rule: 502 Bad Gateway or 504 Gateway Timeout."""
    code = _get_dominant_error_code(check_result)
    if code not in (502, 504):
        return None

    return make_rca_result(
        root_cause=(
            f"HTTP {code} is the dominant error. Nginx is acting as a reverse proxy "
            f"and cannot reach the upstream application server. The upstream app "
            f"has likely crashed, is not running, or is timing out."
        ),
        confidence="HIGH",
        action_steps=[
            "1. Check if the upstream application is running: 'systemctl status my-app' "
            "or 'docker ps'.",
            "2. Restart the upstream application: 'systemctl restart my-app'.",
            "3. Check the upstream application logs for crash details.",
            "4. Verify Nginx proxy_pass configuration points to the correct port.",
        ],
        gcp_runbook_equivalent=(
            "On GCP: If using an HTTP Load Balancer, 502 means the backend instances\n"
            "are failing health checks. Check the Instance Group health status:\n"
            "gcloud compute backend-services get-health my-backend --global"
        ),
    )


def _rule_internal_server_error(check_result: dict) -> dict | None:
    """Rule: 500 Internal Server Error."""
    code = _get_dominant_error_code(check_result)
    if code != 500:
        return None

    return make_rca_result(
        root_cause=(
            f"HTTP 500 Internal Server Error is dominant. The upstream application "
            f"is catching exceptions or crashing while processing requests, OR "
            f"there is a misconfiguration in Nginx itself (e.g., rewrite rule failure)."
        ),
        confidence="HIGH",
        action_steps=[
            "1. Check the upstream application's internal error logs (not just Nginx logs).",
            "2. Check Nginx error logs specifically: 'tail -n 50 /var/log/nginx/error.log'.",
            "3. Verify file permissions if the app is trying to write to disk.",
            "4. Check for database connection failures in the app logs.",
        ],
        gcp_runbook_equivalent=(
            "On GCP: Search Cloud Logging for errors from the application itself, "
            "not just the load balancer:\n"
            "resource.type=\"gce_instance\" severity>=ERROR"
        ),
    )


def _rule_service_unavailable(check_result: dict) -> dict | None:
    """Rule: 503 Service Unavailable."""
    code = _get_dominant_error_code(check_result)
    if code != 503:
        return None

    return make_rca_result(
        root_cause=(
            f"HTTP 503 Service Unavailable is dominant. The server is either "
            f"intentionally in maintenance mode, or it is severely overloaded and "
            f"rejecting connections (e.g., connection limits reached)."
        ),
        confidence="HIGH",
        action_steps=[
            "1. Check if a maintenance page is currently deployed.",
            "2. Check if Nginx connection limits or request rate limits (limit_req) are triggered.",
            "3. Monitor CPU and Memory to see if the server is overloaded.",
            "4. Restart Nginx to clear stuck connections: 'systemctl restart nginx'.",
        ],
        gcp_runbook_equivalent=(
            "On GCP: An autoscaler might be struggling to add capacity fast enough.\n"
            "Check Cloud Monitoring for CPU utilization across the instance group."
        ),
    )


def _rule_forbidden_or_unauthorized(check_result: dict) -> dict | None:
    """Rule: 403 Forbidden or 401 Unauthorized spike."""
    # This rule triggers if the overall check failed (maybe 4xx were factored in,
    # or it's a general health warning) and 403/401 is dominant.
    # Our check focuses on 5xx for status, but we'll include this for completeness if we expand it.
    code = _get_dominant_error_code(check_result, server_errors_only=False)
    if code not in (401, 403):
        return None

    return make_rca_result(
        root_cause=(
            f"HTTP {code} is dominant. This indicates an authentication or permissions "
            f"failure. If unexpected, it may indicate a misconfigured directory index, "
            f"bad file permissions, or a Web Application Firewall (WAF) blocking traffic."
        ),
        confidence="MEDIUM",
        action_steps=[
            "1. Check Nginx file permissions: ensure the web root is readable by 'www-data'.",
            "2. Check if an index.html or index.php file is missing.",
            "3. If using a WAF (like ModSecurity or Cloud Armor), check its block logs.",
        ],
        gcp_runbook_equivalent=(
            "On GCP: Check Google Cloud Armor logs to see if a security policy\n"
            "is actively blocking requests: logName=\"projects/.../logs/compute.googleapis.com%2Fsecurity_policies\""
        ),
    )


def _rule_general_5xx(check_result: dict) -> dict | None:
    """Rule: General elevated 5xx rate without a single dominant code."""
    status = check_result.get("status")
    if status not in (Status.CRITICAL, Status.WARNING):
        return None
        
    error_rate = check_result.get("value", 0)
    
    return make_rca_result(
        root_cause=(
            f"Nginx is returning a high rate ({error_rate}%) of 5xx server errors, "
            f"but no single specific error code is dominant enough to pinpoint the exact cause."
        ),
        confidence="LOW",
        action_steps=[
            "1. Inspect the Nginx error log: 'tail -n 100 /var/log/nginx/error.log'.",
            "2. Cross-reference the timestamp of these errors with application deployments.",
            "3. Check system resources (CPU, Memory, Disk) to rule out infrastructure exhaustion.",
        ],
        gcp_runbook_equivalent=(
            "Query Cloud Logging to view all 5xx requests:\n"
            "logName=\"nginx-access\" jsonPayload.status>=\"500\""
        ),
    )


# ─── RCA Engine ───────────────────────────────────────────────────────────────
_NGINX_RULES = [
    _rule_nginx_ok,
    _rule_bad_gateway,              # 502, 504
    _rule_internal_server_error,    # 500
    _rule_service_unavailable,      # 503
    _rule_forbidden_or_unauthorized,# 401, 403
    _rule_general_5xx,              # Fallback for elevated errors
]


def analyze(check_result: dict) -> dict:
    """Run all Nginx RCA rules against an nginx_check result."""
    for rule in _NGINX_RULES:
        result = rule(check_result)
        if result is not None:
            return result

    # Fallback
    return make_rca_result(
        root_cause="Nginx error rate is elevated but the cause is undetermined.",
        confidence="LOW",
        action_steps=["Manually investigate Nginx logs inside the VM."],
        gcp_runbook_equivalent="gcloud compute ssh web-server-01 -- 'tail -f /var/log/nginx/error.log'",
    )
