"""
scripts/generate_traffic.py
─────────────────────────────────────────────────────────────────────────────
Helper script to generate fake HTTP traffic against the local Nginx container.
This populates the docker/nginx_logs/access.log file so the Nginx Health Check
(Phase 3) has real data to analyze.

Usage:
  python scripts/generate_traffic.py           # Sends 20 normal requests (200 OK)
  python scripts/generate_traffic.py --errors  # Sends a burst of 502/500 errors
"""

import urllib.request
import urllib.error
import argparse
import time
import random

def send_request(url: str):
    """Send a single HTTP GET request to the given URL."""
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'CloudGuard-TrafficGen/1.0'})
        with urllib.request.urlopen(req, timeout=2) as response:
            return response.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None

def main():
    parser = argparse.ArgumentParser(description="Generate Nginx traffic")
    parser.add_argument("--errors", action="store_true", help="Generate 502/500 errors instead of 200s")
    parser.add_argument("--count", type=int, default=20, help="Number of requests to send")
    args = parser.parse_args()

    base_url = "http://localhost:8080"
    
    print(f"Sending {args.count} requests to {base_url}...")
    
    success_count = 0
    error_count = 0
    
    for i in range(args.count):
        # The Nginx config in Phase 0 routes /api to a fake upstream (which is down, causing 502)
        # and /error to return 500.
        # If --errors is set, we hit those endpoints. Otherwise we hit / (returns 200).
        if args.errors:
            path = random.choice(["/api", "/error", "/api", "/api"]) # mostly 502s, some 500s
        else:
            path = "/"
            
        status = send_request(base_url + path)
        
        if status:
            if status >= 400:
                print(f"  [{i+1}/{args.count}] \033[91m{status} ERROR\033[0m ({path})")
                error_count += 1
            else:
                print(f"  [{i+1}/{args.count}] \033[92m{status} OK\033[0m ({path})")
                success_count += 1
        else:
            print(f"  [{i+1}/{args.count}] \033[93mFAILED TO CONNECT\033[0m - Is Docker running?")
            break
            
        time.sleep(0.1) # brief pause between requests
        
    print(f"\nDone! Generated {success_count} successful requests and {error_count} error requests.")
    print("Run 'python checks/run_nginx_check.py' to see the logs analyzed.")

if __name__ == "__main__":
    main()
