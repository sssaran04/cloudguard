# ─────────────────────────────────────────────────────────────────────────────
# Dockerfile — CloudGuard Simulated VM
# ─────────────────────────────────────────────────────────────────────────────
#
# PURPOSE:
#   This container simulates a GCP Compute Engine VM running Ubuntu + Nginx.
#   In a real GCP setup, this would be an actual VM instance you'd SSH into.
#   Here, Docker gives us a real Linux process tree, a real Nginx service,
#   and real log files — everything the CloudGuard health checks need to
#   interact with.
#
# REAL GCP EQUIVALENT:
#   gcloud compute instances create web-server-01 \
#     --image-family=ubuntu-2204-lts \
#     --image-project=ubuntu-os-cloud \
#     --machine-type=e2-medium \
#     --metadata=startup-script='apt-get update && apt-get install -y nginx && systemctl start nginx'
#
# BASE IMAGE:
#   ubuntu:22.04 — matches what you'd typically choose for a GCP Ubuntu VM.
#   Using a specific version tag (not 'latest') for reproducibility.
# ─────────────────────────────────────────────────────────────────────────────

FROM ubuntu:22.04

# Avoid interactive prompts during package installation
ENV DEBIAN_FRONTEND=noninteractive

# ── Install Nginx and utilities ───────────────────────────────────────────────
# procps  → provides 'ps' command (needed for process checks)
# net-tools → provides 'netstat' (legacy; we'll also use 'ss')
# iproute2  → provides 'ss' (modern socket stats — preferred over netstat)
# curl      → useful for HTTP health checks inside the container
# vim       → useful for editing config files during demos
RUN apt-get update && apt-get install -y \
    nginx \
    procps \
    net-tools \
    iproute2 \
    curl \
    vim \
    && rm -rf /var/lib/apt/lists/*

# ── Configure Nginx ───────────────────────────────────────────────────────────
# Copy our custom Nginx config into the container.
# This gives us a predictable config we can demo breaking and fixing.
COPY nginx.conf /etc/nginx/nginx.conf

# Copy a simple demo web page so HTTP requests return something meaningful.
COPY html/ /var/www/html/

# ── Expose ports ──────────────────────────────────────────────────────────────
# Port 80  → HTTP (simulates what the GCP firewall rule "allow-http" would permit)
# Port 22  → SSH  (we're not running sshd here; just documenting the concept)
EXPOSE 80

# ── Create log directory ──────────────────────────────────────────────────────
# Nginx writes access/error logs here.
# Cloud Logging's Ops Agent would collect from this same path on a real VM.
RUN mkdir -p /var/log/nginx

# ── Startup ───────────────────────────────────────────────────────────────────
# We use 'nginx -g "daemon off;"' so Nginx runs in the foreground,
# which is the correct way to run a service inside a Docker container.
# In a real VM, systemd would manage nginx as a background daemon.
CMD ["nginx", "-g", "daemon off;"]
