"""
tests/test_report_generator.py
─────────────────────────────────────────────────────────────────────────────
Phase 8 Tests — Incident Report Generator
"""

import os
import sys
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.report_generator import generate_report
from checks.base import Status

def test_generate_report(monkeypatch):
    # Setup mock data
    mock_results = [
        {
            "check_id": "cpu",
            "check_result": {
                "check_name": "High CPU",
                "status": Status.CRITICAL,
                "value": 99.5,
                "unit": "%",
                "diagnosis": "CPU is pegged."
            },
            "rca_result": {
                "root_cause": "Bitcoin miner process running.",
                "confidence": "HIGH",
                "action_steps": ["Kill process"],
                "gcp_runbook_equivalent": "Check VM metrics"
            }
        },
        {
            "check_id": "disk",
            "check_result": {
                "check_name": "Disk Nearly Full",
                "status": Status.OK,
                "value": 45.0,
                "unit": "%",
                "diagnosis": "Disk is fine."
            },
            "rca_result": {
                "root_cause": "No issue.",
                "confidence": "HIGH",
                "action_steps": [],
                "gcp_runbook_equivalent": ""
            }
        }
    ]
    
    # Use a temporary directory for tests so we don't pollute the real reports dir
    with tempfile.TemporaryDirectory() as tmpdir:
        monkeypatch.setattr("engine.report_generator._REPORTS_DIR", tmpdir)
        
        filepath = generate_report(mock_results)
        
        # Verify file was created
        assert os.path.exists(filepath)
        assert filepath.endswith(".md")
        assert filepath.startswith(tmpdir)
        
        # Verify content
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
            
        assert "CloudGuard — Incident Post-Mortem Report" in content
        assert "Overall Health Score:" in content
        assert "2 checks" in content
        assert "1 critical" in content
        assert "High CPU" in content
        assert "Disk Nearly Full" in content
        assert "Bitcoin miner process running." in content
        assert "Kill process" in content
        
        # Verify overall score calculation
        # cpu=99.5 -> score 1
        # disk OK -> score 100
        # avg = 50.5 -> 51
        assert "50%" in content or "51%" in content # Might round depending on implementation
