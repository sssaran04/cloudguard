# ☁️ CloudGuard

> **An automated GCP Infrastructure Health & Troubleshooting Assistant**

CloudGuard is a diagnostic engine and dashboard that simulates checking a Google Cloud Platform (GCP) Compute Engine VM for common infrastructure issues. It runs a suite of automated health checks, performs Root Cause Analysis (RCA) on any failures, and generates human-readable diagnostics to help SREs triage incidents faster.

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![Flask](https://img.shields.io/badge/Flask-Web%20Dashboard-lightgrey.svg)
![Jinja2](https://img.shields.io/badge/Jinja2-Post--Mortem%20Reports-red.svg)

---

## 🚀 Features

* **Unified Diagnostic Engine:** Dynamically loads and runs independent health check modules.
* **Root Cause Analysis (RCA):** Doesn't just say *what* is wrong, but tells you *why* (e.g., distinguishing between a traffic spike vs. a crashed upstream application server).
* **Web Dashboard:** A responsive, modern frontend built with Flask and Vanilla HTML/CSS/JS (dark mode, glassmorphism).
* **Incident Report Generator:** Automates the creation of SRE post-mortem reports using Jinja2 templates.
* **Production Ready Layer:** Includes configuration toggles and factory patterns to easily swap the simulated data layer with real `google-cloud-monitoring` and `google-cloud-logging` SDKs.

---

## 🛠️ The Checks

| Check | What it looks for | RCA Capabilities |
|---|---|---|
| **High CPU** | Queries simulated Cloud Monitoring for CPU > 80% | Identifies Bitcoin miners, runaway Python scripts, or legitimate traffic spikes. |
| **Disk Space** | Checks if `/dev/sda1` is > 90% full | Detects log rotation failures or large temp files. |
| **Nginx Health** | Parses simulated Cloud Logging for HTTP 5xx errors | Differentiates between 502 (Bad Gateway) and 504 (Timeout). |
| **SSH Auth** | Scans `/var/log/auth.log` for brute-force attempts | Identifies Distributed Botnet Attacks vs. Single IP attacks. |
| **Service Status** | Executes `systemctl` checks inside the VM | Detects crashed critical services (`sshd`, `nginx`). |

---

## 🏗️ Architecture

CloudGuard is built with a modular, decoupled architecture:

1. **`checks/`**: Independent modules that fetch data and return a standardized `Status` (OK, WARNING, CRITICAL).
2. **`rca/`**: Logic that runs *only* when a check fails to determine the root cause.
3. **`engine/`**: The core orchestrator (`core.py`) that marries checks and RCAs safely.
4. **`gcp_sim/` vs `gcp_live/`**: The data layer. By default, `config.py` uses `gcp_sim/` to query a local Docker container (`cloudguard-vm`). Setting `USE_REAL_GCP=True` swaps this to the `gcp_live/` stubs designed for the official Google Cloud SDKs.

---

## 💻 How to Run It

### 1. Prerequisites
- Python 3.10+
- Docker Desktop (must be running)

### 2. Setup the Environment
Clone the repository and start the simulated GCP VM:
```bash
git clone https://github.com/sssaran04/cloudguard.git
cd cloudguard

# Start the simulated VM
docker build -t cloudguard-vm -f docker/Dockerfile .
docker run -d --name cloudguard-vm cloudguard-vm

# Install dependencies
python -m venv venv
venv\Scripts\activate  # (Windows)
pip install -r requirements.txt
```

### 3. Run the CLI
Run the diagnostic engine in your terminal:
```bash
python cloudguard.py
```

### 4. Run the Web Dashboard
Launch the interactive Flask UI:
```bash
python cloudguard.py --dashboard
```
Then navigate to [http://localhost:5000](http://localhost:5000)

### 5. Generate a Post-Mortem Report
Automatically generate a Markdown incident report:
```bash
python cloudguard.py --report
```
Check the `reports/` folder for the output!

---

## 🌐 Transitioning to Real GCP

This project is currently configured to run 100% locally to avoid GCP billing costs. However, it is architected for production.

To see how CloudGuard connects to real GCP resources:
1. Open `config.py` and set `USE_REAL_GCP = True`.
2. Inspect `gcp_live/monitoring_client.py` and `gcp_live/logging_client.py`. These files contain the exact `google-cloud-*` SDK commands required to fetch the identical metrics from a real Compute Engine VM.

---
*Created as a capstone project demonstrating Python, Systems Engineering, and Cloud Architecture skills.*
