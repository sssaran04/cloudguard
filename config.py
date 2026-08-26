"""
config.py
─────────────────────────────────────────────────────────────────────────────
CloudGuard Configuration
"""

import os
from dotenv import load_dotenv

# Load variables from .env file if it exists
load_dotenv()

# ── Feature Flags ──────────────────────────────────────────────────────────────
# When False (default), CloudGuard uses the `gcp_sim/` layer to query the local
# Docker VM and simulated metrics.
# When True, CloudGuard uses the `gcp_live/` layer to query actual GCP APIs.
USE_REAL_GCP = os.getenv("USE_REAL_GCP", "false").lower() == "true"

# ── GCP Configuration ──────────────────────────────────────────────────────────
# Only required if USE_REAL_GCP is True
GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "my-gcp-project")
GCP_ZONE = os.getenv("GCP_ZONE", "us-central1-a")
GCP_INSTANCE_NAME = os.getenv("GCP_INSTANCE_NAME", "web-server-01")

def get_monitoring_client():
    """Factory method to get the correct monitoring client based on config."""
    if USE_REAL_GCP:
        from gcp_live import monitoring_client
        return monitoring_client.get_client()
    else:
        from gcp_sim import monitoring_client
        return monitoring_client.get_client()

def get_logging_client():
    """Factory method to get the correct logging client based on config."""
    if USE_REAL_GCP:
        from gcp_live import logging_client
        return logging_client.get_client()
    else:
        from gcp_sim import logging_client
        return logging_client.get_client()

def get_vm_executor():
    """Factory method to get the correct VM executor based on config."""
    if USE_REAL_GCP:
        from gcp_live import vm_executor
        return vm_executor
    else:
        from gcp_sim import vm_executor
        return vm_executor

