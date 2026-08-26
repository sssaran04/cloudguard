"""
tests/test_dashboard.py
─────────────────────────────────────────────────────────────────────────────
Phase 7 Tests — Web Dashboard
"""

import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dashboard.app import app
from checks.base import Status

@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

def test_index_route(client):
    """Test that the index route serves HTML."""
    response = client.get("/")
    assert response.status_code == 200
    assert b"CloudGuard" in response.data
    assert b"<!DOCTYPE html>" in response.data

def test_api_diagnostics(client, monkeypatch):
    """Test that the API returns the diagnostic results as JSON."""
    # Mock the engine so we don't actually run checks that might fail/hang in tests
    def mock_run_all(checks_to_run=None):
        return [
            {
                "check_id": "mock_check",
                "check_result": {
                    "check_name": "Mock Check",
                    "status": Status.OK,
                    "value": 100,
                    "unit": "%",
                    "diagnosis": "All good."
                },
                "rca_result": {
                    "root_cause": "No issue.",
                    "action_steps": []
                }
            }
        ]
        
    monkeypatch.setattr("dashboard.app.run_all", mock_run_all)
    
    response = client.get("/api/diagnostics")
    assert response.status_code == 200
    assert response.is_json
    
    data = response.get_json()
    assert data["status"] == "success"
    assert len(data["data"]) == 1
    assert data["data"][0]["check_id"] == "mock_check"
    assert data["data"][0]["check_result"]["status"] == "OK"
