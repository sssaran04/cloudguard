"""
dashboard/app.py
─────────────────────────────────────────────────────────────────────────────
Phase 7 — Web Dashboard Backend

This module exposes a Flask application that serves the static frontend files
and provides an API endpoint to run the CloudGuard diagnostic engine.
"""

import os
import sys
from flask import Flask, jsonify, send_from_directory

# Ensure engine is accessible
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from engine.core import run_all

# Initialize Flask app pointing to the static folder for serving frontend files
app = Flask(__name__, static_folder="static", static_url_path="")

@app.route("/")
def index():
    """Serve the main frontend HTML."""
    return send_from_directory(app.static_folder, "index.html")

@app.route("/api/diagnostics")
def run_diagnostics():
    """
    Run all diagnostic checks and return the JSON results.
    This replaces the CLI text output from Phase 6.
    """
    try:
        results = run_all()
        return jsonify({"status": "success", "data": results})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

def start_server(port=5000):
    """Start the development server."""
    # Turn off reloader to avoid issues when spawned from our CLI
    app.run(host="0.0.0.0", port=port, debug=True, use_reloader=False)
