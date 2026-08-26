"""
scripts/generate_ssh_traffic.py
─────────────────────────────────────────────────────────────────────────────
Helper script to generate fake SSH authentication logs.
It writes these logs to docker/system_logs/auth.log, which the 
SimulatedLoggingClient reads from.

Usage:
  python scripts/generate_ssh_traffic.py --type single-ip  # Simulates one IP brute forcing
  python scripts/generate_ssh_traffic.py --type botnet     # Simulates multiple IPs (botnet)
  python scripts/generate_ssh_traffic.py --type ok         # Simulates normal background noise
"""

import os
import argparse
import random
from datetime import datetime, timezone, timedelta

# Create the directory if it doesn't exist
LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "docker", "system_logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "auth.log")


def generate_logs(attack_type: str, count: int):
    now = datetime.now(timezone.utc)
    
    logs = []
    
    # ── Single IP Brute Force ────────────────────────────────────────────────
    if attack_type == "single-ip":
        attacker_ip = "192.168.1.100"
        users = ["root", "admin", "ubuntu", "user", "test"]
        print(f"Generating {count} failed logins from a single IP: {attacker_ip}")
        for i in range(count):
            timestamp = (now - timedelta(seconds=count - i)).strftime("%b %d %H:%M:%S")
            user = random.choice(users)
            logs.append(f"{timestamp} cloudguard-vm sshd[1234]: Failed password for invalid user {user} from {attacker_ip} port 3456 ssh2")

    # ── Distributed Botnet ───────────────────────────────────────────────────
    elif attack_type == "botnet":
        print(f"Generating {count} failed logins from multiple randomized IPs")
        for i in range(count):
            timestamp = (now - timedelta(seconds=count - i)).strftime("%b %d %H:%M:%S")
            attacker_ip = f"{random.randint(10, 200)}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(0, 255)}"
            user = "root"
            logs.append(f"{timestamp} cloudguard-vm sshd[1234]: Failed password for {user} from {attacker_ip} port 4567 ssh2")

    # ── Normal Noise ─────────────────────────────────────────────────────────
    else:
        print(f"Generating {count} background noise logs (few failures)")
        for i in range(count):
            timestamp = (now - timedelta(seconds=count - i)).strftime("%b %d %H:%M:%S")
            attacker_ip = "10.0.0.5"
            if i % 5 == 0:
                logs.append(f"{timestamp} cloudguard-vm sshd[1234]: Failed password for alice from {attacker_ip} port 2222 ssh2")
            else:
                logs.append(f"{timestamp} cloudguard-vm sshd[1234]: Accepted publickey for alice from {attacker_ip} port 2222 ssh2")

    # Write to file
    with open(LOG_FILE, "a") as f:
        for line in logs:
            f.write(line + "\n")
            
    print(f"Wrote {count} lines to {LOG_FILE}")
    print("Run 'python checks/run_ssh_check.py' to see the logs analyzed.")


def main():
    parser = argparse.ArgumentParser(description="Generate SSH auth logs")
    parser.add_argument(
        "--type", 
        choices=["single-ip", "botnet", "ok"], 
        default="single-ip",
        help="Type of traffic to generate"
    )
    parser.add_argument("--count", type=int, default=30, help="Number of log lines to generate")
    args = parser.parse_args()

    generate_logs(args.type, args.count)


if __name__ == "__main__":
    main()
