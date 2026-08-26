"""
engine/report_generator.py
─────────────────────────────────────────────────────────────────────────────
Phase 8 — Incident Report Generator

Takes the output from the Unified Engine and renders a Markdown report
using Jinja2 templates.
"""

import os
import datetime
from jinja2 import Environment, FileSystemLoader
from checks.base import Status

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TEMPLATE_DIR = os.path.join(_PROJECT_ROOT, "templates")
_REPORTS_DIR = os.path.join(_PROJECT_ROOT, "reports")

def generate_report(results: list[dict]) -> str:
    """
    Generates a Markdown report from the engine results.
    
    Args:
        results: The list of dicts returned by engine.core.run_all()
        
    Returns:
        The absolute path to the generated Markdown file.
    """
    if not os.path.exists(_REPORTS_DIR):
        os.makedirs(_REPORTS_DIR)
        
    env = Environment(loader=FileSystemLoader(_TEMPLATE_DIR))
    template = env.get_template("report_template.md.j2")
    
    # Calculate stats
    num_criticals = sum(1 for r in results if r["check_result"]["status"] in (Status.CRITICAL, Status.ERROR))
    num_warnings = sum(1 for r in results if r["check_result"]["status"] == Status.WARNING)
    num_oks = sum(1 for r in results if r["check_result"]["status"] == Status.OK)
    total_checks = len(results)
    
    # Calculate a simplified overall score
    total_score = 0
    for r in results:
        cr = r["check_result"]
        if cr["status"] == Status.OK:
            total_score += 100
        else:
            val = cr.get("value")
            if val is not None and isinstance(val, (int, float)):
                total_score += min(100, max(0, 100 - val))
            else:
                total_score += 50
                
    overall_score = round(total_score / total_checks) if total_checks > 0 else 0
    
    # Render template
    timestamp_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rendered_md = template.render(
        timestamp=timestamp_str,
        overall_score=overall_score,
        total_checks=total_checks,
        num_criticals=num_criticals,
        num_warnings=num_warnings,
        num_oks=num_oks,
        results=results
    )
    
    # Save file
    safe_time = timestamp_str.replace(":", "").replace("-", "")
    filename = f"incident_report_{safe_time}.md"
    filepath = os.path.join(_REPORTS_DIR, filename)
    
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(rendered_md)
        
    return filepath
