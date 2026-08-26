"""
gcp_sim/__init__.py
─────────────────────────────────────────────────────────────────────────────
GCP Simulation Layer — Package Initializer

This package provides fake (simulated) versions of GCP SDK clients.
Import from here to get the right client depending on the USE_REAL_GCP config.

Usage:
    from gcp_sim import monitoring_client, logging_client
    mon = monitoring_client.get_client()
    log = logging_client.get_client()
"""

# Version of the simulation layer
__version__ = "0.1.0"
__description__ = "Local simulation of GCP SDK clients for CloudGuard"
