"""
tests/test_engine.py
─────────────────────────────────────────────────────────────────────────────
Phase 6 Tests — Unified Engine
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.core import run_all, get_available_checks, _REGISTRY
from checks.base import Status

def test_get_available_checks():
    checks = get_available_checks()
    assert "cpu" in checks
    assert "disk" in checks
    assert "nginx" in checks
    assert "ssh" in checks
    assert "service" in checks
    assert len(checks) == len(_REGISTRY)

def test_run_all_specific_check():
    # Only run the CPU check
    results = run_all(checks_to_run=["cpu"])
    assert len(results) == 1
    assert results[0]["check_id"] == "cpu"
    assert "check_result" in results[0]
    assert "rca_result" in results[0]

def test_run_all_no_crash_on_failure(monkeypatch):
    # Mock a check to throw an exception
    def mock_run():
        raise ValueError("Simulated crash")
        
    # We monkeypatch the first registry entry to point to our mock
    original_run = _REGISTRY[0]["run"]
    try:
        _REGISTRY[0]["run"] = mock_run
        
        results = run_all(checks_to_run=[_REGISTRY[0]["id"]])
        assert len(results) == 1
        
        # The engine should catch the crash and return an ERROR status
        assert results[0]["check_result"]["status"] == Status.ERROR
        assert "Simulated crash" in results[0]["check_result"]["diagnosis"]
    finally:
        _REGISTRY[0]["run"] = original_run
