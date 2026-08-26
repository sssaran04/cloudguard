"""
gcp_live/vm_executor.py
─────────────────────────────────────────────────────────────────────────────
Phase 9 — Production GCP Integration (STUB)
"""

import subprocess

def run_on_vm(command: list[str], timeout: int = 10) -> subprocess.CompletedProcess:
    """
    On a real GCP deployment, the CloudGuard Python application would be 
    running *directly* on the Compute Engine VM.
    Therefore, we do not need `docker exec`. We simply execute the command locally.
    """
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            args=command,
            returncode=-1,
            stdout="",
            stderr="Failed to execute command. Executable not found.",
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            args=command,
            returncode=-2,
            stdout="",
            stderr=f"Command timed out after {timeout} seconds",
        )
