"""
gcp_sim/monitoring_client.py
─────────────────────────────────────────────────────────────────────────────
SIMULATION MODULE — Fake Google Cloud Monitoring Client

PURPOSE:
    This module pretends to be the real 'google-cloud-monitoring' Python SDK.
    It exposes the same method names and return shapes that the real SDK uses,
    but instead of calling GCP APIs, it reads live metrics from the local
    machine using the 'psutil' library.

REAL GCP EQUIVALENT:
    In a real deployment, you would replace this entire file with calls to:
        from google.cloud import monitoring_v3
        client = monitoring_v3.MetricServiceClient()
        results = client.list_time_series(request={...})
    The calling code (health checks) would not need to change at all —
    only this simulation module would be swapped out.

WHY THIS DESIGN:
    By hiding the simulation behind the same interface as the real SDK,
    the health-check engine stays honest — it issues real SDK-shaped calls
    and gets real-looking responses, but everything runs locally.

INTERVIEW TALKING POINT:
    "I designed a simulation layer that mirrors the Google Cloud Monitoring
     SDK interface. The health checks call monitoring_client.get_cpu_usage()
     just like they would against real GCP — only the underlying data source
     changes. This is the Adapter design pattern."
"""

import psutil
import time
from typing import Optional


# ─── Data Shapes ──────────────────────────────────────────────────────────────
# These dataclasses match the shape of what Cloud Monitoring returns.
# Real SDK returns google.cloud.monitoring_v3.types.TimeSeries objects;
# we return plain dicts with the same key names for simplicity.

def _make_time_series(metric_type: str, value: float, unit: str) -> dict:
    """
    Build a response dict that mirrors a Cloud Monitoring TimeSeries object.

    Real SDK equivalent:
        google.cloud.monitoring_v3.types.TimeSeries
        {metric: {type: ..., labels: {}}, points: [{value: ..., interval: {...}}]}
    """
    return {
        "metric": {
            "type": f"compute.googleapis.com/{metric_type}",
            "labels": {
                "instance_name": "web-server-01",
                "zone": "us-central1-a"
            }
        },
        "resource": {
            "type": "gce_instance",
            "labels": {
                "project_id": "cloudguard-demo",
                "instance_id": "1234567890123456789",
                "zone": "us-central1-a"
            }
        },
        "points": [
            {
                "interval": {
                    "start_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "end_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                },
                "value": {
                    "double_value": value,
                    "unit": unit
                }
            }
        ]
    }


class SimulatedMonitoringClient:
    """
    SIMULATION of google.cloud.monitoring_v3.MetricServiceClient

    A real MetricServiceClient would authenticate with GCP and query
    time-series data from Cloud Monitoring. This client reads the same
    metrics from the local machine via psutil instead.

    Usage is identical from the caller's perspective:
        client = SimulatedMonitoringClient()
        cpu = client.get_cpu_usage()
        # vs real:
        # client = monitoring_v3.MetricServiceClient()
        # series = client.list_time_series(request={...})
    """

    def __init__(self, project_id: str = "cloudguard-demo"):
        """
        Initialize the client.

        Real SDK equivalent:
            monitoring_v3.MetricServiceClient(credentials=service_account.Credentials(...))
        """
        # SIMULATION: no actual GCP authentication happens here.
        # A real client would validate credentials at construction time.
        self.project_id = project_id
        self.project_name = f"projects/{project_id}"

    def get_cpu_usage(self, interval_seconds: float = 1.0) -> dict:
        """
        Return current CPU utilization as a Cloud Monitoring TimeSeries dict.

        Real GCP metric name: compute.googleapis.com/instance/cpu/utilization
        Real SDK call:
            client.list_time_series(request={
                "name": project_name,
                "filter": 'metric.type="compute.googleapis.com/instance/cpu/utilization"',
                "interval": TimeInterval(...)
            })

        Returns:
            dict: TimeSeries-shaped dict with CPU % as a 0.0–100.0 double.
        """
        # SIMULATION: psutil.cpu_percent() reads real local CPU usage.
        # interval=1.0 means it samples over 1 second (more accurate than 0).
        cpu_percent = psutil.cpu_percent(interval=interval_seconds)
        return _make_time_series(
            metric_type="instance/cpu/utilization",
            value=cpu_percent,
            unit="percent"
        )

    def get_memory_usage(self) -> dict:
        """
        Return current memory utilization as a Cloud Monitoring TimeSeries dict.

        Real GCP metric name: compute.googleapis.com/instance/memory/balloon/ram_used
        (Note: GCP doesn't expose guest memory natively without a monitoring agent;
         the agent would report this metric. Here we read it directly via psutil.)

        Returns:
            dict: TimeSeries-shaped dict with memory usage % as a 0.0–100.0 double.
        """
        # SIMULATION: psutil reads the local machine's memory stats.
        mem = psutil.virtual_memory()
        return _make_time_series(
            metric_type="instance/memory/utilization",
            value=mem.percent,
            unit="percent"
        )

    def get_disk_usage(self, path: str = "/") -> dict:
        """
        Return current disk utilization for the given path.

        Real GCP metric name: compute.googleapis.com/instance/disk/used_bytes
        (Reported by the Cloud Monitoring agent installed on the VM.)

        Args:
            path: Filesystem mount point to check. Defaults to root "/".
                  On Windows this would be a drive letter like "C:\\".

        Returns:
            dict: TimeSeries-shaped dict with disk usage % as a 0.0–100.0 double.
        """
        # SIMULATION: psutil.disk_usage() reads the local filesystem.
        disk = psutil.disk_usage(path)
        return _make_time_series(
            metric_type="instance/disk/utilization",
            value=disk.percent,
            unit="percent"
        )

    def get_network_sent_bytes(self) -> dict:
        """
        Return total bytes sent over all network interfaces since boot.

        Real GCP metric: compute.googleapis.com/instance/network/sent_bytes_count

        Returns:
            dict: TimeSeries-shaped dict with bytes sent as a double.
        """
        # SIMULATION: psutil.net_io_counters() reads local NIC stats.
        net = psutil.net_io_counters()
        return _make_time_series(
            metric_type="instance/network/sent_bytes_count",
            value=float(net.bytes_sent),
            unit="bytes"
        )

    def get_network_recv_bytes(self) -> dict:
        """
        Return total bytes received over all network interfaces since boot.

        Real GCP metric: compute.googleapis.com/instance/network/received_bytes_count

        Returns:
            dict: TimeSeries-shaped dict with bytes received as a double.
        """
        # SIMULATION: psutil.net_io_counters() reads local NIC stats.
        net = psutil.net_io_counters()
        return _make_time_series(
            metric_type="instance/network/received_bytes_count",
            value=float(net.bytes_recv),
            unit="bytes"
        )


def get_client(project_id: str = "cloudguard-demo") -> SimulatedMonitoringClient:
    """
    Factory function — returns the simulation client.

    REAL GCP SWAP POINT:
        To use real Cloud Monitoring, replace this function body with:
            from google.cloud import monitoring_v3
            return monitoring_v3.MetricServiceClient()
        Everything that calls get_client() continues to work unchanged.
    """
    # SIMULATION: returns a local psutil-backed client, not a real GCP client.
    return SimulatedMonitoringClient(project_id=project_id)
