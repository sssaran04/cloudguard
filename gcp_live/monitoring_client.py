"""
gcp_live/monitoring_client.py
─────────────────────────────────────────────────────────────────────────────
Phase 9 — Production GCP Integration (STUB)

This file demonstrates how the SimulatedMonitoringClient would be replaced
by the official Google Cloud SDK in a real production environment.
"""

# import google.cloud.monitoring_v3 as monitoring_v3
# from google.cloud.monitoring_v3.types import TimeInterval

class RealMonitoringClient:
    def __init__(self):
        # self.client = monitoring_v3.MetricServiceClient()
        # self.project_name = f"projects/{config.GCP_PROJECT_ID}"
        pass

    def get_cpu_utilization(self, minutes_ago: int = 5) -> dict:
        """
        Queries Cloud Monitoring for agent.googleapis.com/cpu/utilization
        """
        raise NotImplementedError("GCP live integration is a stub. Set USE_REAL_GCP=False to run locally.")
        
        # Example Implementation:
        # request = monitoring_v3.ListTimeSeriesRequest(
        #     name=self.project_name,
        #     filter='metric.type="agent.googleapis.com/cpu/utilization" AND resource.labels.instance_id="..."',
        #     interval=TimeInterval(
        #         end_time=now(),
        #         start_time=now_minus(minutes_ago)
        #     ),
        # )
        # return self.client.list_time_series(request)

    def get_disk_usage(self, path: str = "/") -> dict:
        raise NotImplementedError()

def get_client():
    return RealMonitoringClient()
