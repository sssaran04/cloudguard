"""
gcp_live/logging_client.py
─────────────────────────────────────────────────────────────────────────────
Phase 9 — Production GCP Integration (STUB)
"""

# from google.cloud import logging

class RealLoggingClient:
    def __init__(self):
        # self.client = logging.Client()
        pass

    def list_entries(self, log_name: str, minutes_ago: int = 15) -> list[str]:
        """
        Queries Cloud Logging for the specific log_name (e.g., 'nginx-access').
        """
        raise NotImplementedError("GCP live integration is a stub. Set USE_REAL_GCP=False to run locally.")
        
        # Example Implementation:
        # filter_str = f'logName="projects/my-gcp-project/logs/{log_name}" AND timestamp >= "{start_time}"'
        # entries = self.client.list_entries(filter_=filter_str)
        # return [entry.payload for entry in entries]

def get_client():
    return RealLoggingClient()
