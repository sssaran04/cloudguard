# CloudGuard — GCP Infrastructure Health & Troubleshooting Assistant

> A portfolio project demonstrating GCP infrastructure monitoring, incident detection,
> root-cause analysis, and automated reporting — running fully locally with a realistic
> GCP simulation layer.

---

## What Is CloudGuard?

CloudGuard monitors a Linux VM running Nginx (simulating a GCP Compute Engine instance),
detects common infrastructure problems, runs rule-based root-cause analysis, and generates
clean incident reports — all without a live GCP account.

**The key architectural trick:** a `gcp_sim/` layer exposes the same method signatures and
return shapes as the real `google-cloud-*` Python SDKs. The health-check engine never knows
it's talking to a simulation. Swapping in real GCP credentials is a one-line config change.

---

## Project Phases

| Phase | Name                         | Status      |
|-------|------------------------------|-------------|
| 0     | Project Setup                | ✅ Complete |
| 1     | High CPU Detection           | 🔜 Pending  |
| 2     | Disk Nearly Full             | 🔜 Pending  |
| 3     | HTTP Unavailable             | 🔜 Pending  |
| 4     | SSH Connectivity Issue       | 🔜 Pending  |
| 5     | Application Crash Recovery   | 🔜 Pending  |
| 6     | CloudGuard Engine Integration| 🔜 Pending  |
| 7     | Dashboard                    | 🔜 Pending  |
| 8     | Incident Report Generator    | 🔜 Pending  |
| 9     | Polish & Real-GCP-Ready Layer| 🔜 Pending  |

---

## Quick Start

### Prerequisites

- Python 3.11+
- Docker Desktop (for the simulated VM)
- GitHub CLI (`gh`) — optional, for git workflow

### 1. Clone & Set Up Python Environment

```bash
git clone <your-repo-url>
cd cloudguard
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Start the Simulated VM (Docker)

```bash
docker compose up -d
```

This starts a local Ubuntu + Nginx container that acts as the GCP Compute Engine VM.

### 3. Run CloudGuard

```bash
python cloudguard.py
```

---

## Architecture Overview

```
cloudguard/
│
├── cloudguard.py          # Main entry point
│
├── gcp_sim/               # GCP Simulation Layer
│   ├── vm_metadata.json   # Simulates: gcloud compute instances describe
│   ├── firewall_rules.json# Simulates: gcloud compute firewall-rules list
│   ├── monitoring_client.py  # Simulates: google-cloud-monitoring SDK
│   └── logging_client.py     # Simulates: google-cloud-logging SDK
│
├── checks/                # Health check modules (one per phase)
├── rca/                   # Root-cause analysis rules
├── reports/               # Incident report generator
├── dashboard/             # CLI / Web dashboard
├── scripts/               # Bash helper scripts (systemctl, ss, df checks)
├── docker/                # Dockerfile + compose for the simulated VM
├── tests/                 # Unit tests
│
├── requirements.txt
├── docker-compose.yml
├── .env.example
└── documentation.txt      # Phase-by-phase build diary (interview-ready)
```

---

## Real vs Simulated

| Component              | Real or Simulated? | Real GCP Equivalent                        |
|------------------------|--------------------|--------------------------------------------|
| Linux VM + Nginx       | **Real** (Docker)  | GCP Compute Engine instance                |
| CPU / RAM / Disk       | **Real** (psutil)  | Cloud Monitoring metrics                   |
| System logs            | **Real** (file I/O)| Cloud Logging log entries                  |
| VM metadata (zone etc) | **Simulated** JSON | `gcloud compute instances describe`        |
| Firewall rules         | **Simulated** JSON | `gcloud compute firewall-rules list`       |
| Monitoring client API  | **Simulated** class| `google-cloud-monitoring` Python SDK       |
| Logging client API     | **Simulated** class| `google-cloud-logging` Python SDK          |

---

## GCP Concepts Demonstrated

- **Compute Engine**: Virtual machines in GCP — our Docker container simulates one
- **VPC Firewall Rules**: Network-level ingress/egress rules — simulated via JSON
- **Cloud Monitoring**: Metrics collection and alerting — simulated via psutil
- **Cloud Logging**: Centralized log aggregation — simulated via local log files
- **Incident Management**: Detection → RCA → Report lifecycle

---

*See `documentation.txt` for a phase-by-phase build diary written for interview preparation.*
