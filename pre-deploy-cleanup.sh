#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════════
#  pre-deploy-cleanup.sh  —  run on the EC2 box BEFORE every deploy.
#
#  Purpose: guarantee the box has free disk AND free memory before we
#  pull images and roll the stack, so a deploy can never fail from a
#  full disk or trigger the OOM-killer.
#
#  What it does (all safe, none of it touches running app data):
#    1. Prunes unused Docker images, stopped containers, dangling
#       volumes*, and build cache.               (*named app volumes kept)
#    2. Rotates logs: truncates the app log dir and Docker container
#       logs, KEEPING only the last 7 days.
#    3. Vacuums the systemd journal to the last 7 days.
#    4. Clears apt caches and old temp files.
#    5. Drops OS page cache and reports free memory + disk before/after.
#
#  It NEVER removes: running containers, named volumes used by the app
#  (lms_uploads, lms_logs, lms_backups), or the .env file.
#
#  Usage:  bash pre-deploy-cleanup.sh
# ════════════════════════════════════════════════════════════════════
set -uo pipefail   # NOT -e: cleanup is best-effort; one failing step
                   # must not abort the whole deploy.

log() { echo "  $*"; }
hr()  { echo "────────────────────────────────────────────────────────"; }

echo "▶ PRE-DEPLOY CLEANUP"
hr
echo "BEFORE:"
df -h / | awk 'NR==1||/\/$/{print "  disk: "$0}'
free -h | awk '/Mem:/{print "  mem : total="$2" used="$3" free="$4" avail="$7}'
hr

# ── 1. Docker cleanup ───────────────────────────────────────────────
# Remove stopped containers, unused networks, dangling images, and build
# cache. We do NOT use --volumes here so named app volumes are preserved.
log "Docker: removing stopped containers, unused images, build cache ..."
docker container prune -f  >/dev/null 2>&1 || true
docker image prune -af     >/dev/null 2>&1 || true   # -a: also unreferenced tagged images
docker builder prune -af   >/dev/null 2>&1 || true
docker network prune -f    >/dev/null 2>&1 || true
# Only DANGLING volumes (no container references them). Named app volumes
# (lms_uploads/logs/backups) are attached to containers so are never touched.
docker volume prune -f     >/dev/null 2>&1 || true
log "Docker cleanup done."

# ── 2. Rotate Docker container logs — keep last 7 days ──────────────
# Docker's json-file logs already cap at 10m x 3 per container (compose
# logging config). Here we additionally delete any container log file
# older than 7 days as a belt-and-braces measure.
log "Rotating Docker container logs (keep 7 days) ..."
sudo find /var/lib/docker/containers/ -name '*-json.log' -type f -mtime +7 -delete 2>/dev/null || true

# Truncate (not delete) currently-active logs that have grown large, so we
# don't break the file handle of a running container. Only touch files
# bigger than 50 MB.
sudo find /var/lib/docker/containers/ -name '*-json.log' -type f -size +50M \
  -exec truncate -s 0 {} \; 2>/dev/null || true

# ── 3. Rotate application logs — keep last 7 days ───────────────────
# The app writes to the lms_logs named volume, mounted at this path inside
# the backend container. On the host the volume lives under /var/lib/docker.
# We rotate the on-host app log dir if present, plus the repo ./logs dir.
for LOGDIR in "${APP_DIR:-/opt/udumulas-lms}/logs" /var/log/udumulas-lms; do
  if [ -d "$LOGDIR" ]; then
    log "Pruning logs older than 7 days in $LOGDIR ..."
    sudo find "$LOGDIR" -type f -mtime +7 -delete 2>/dev/null || true
    # Truncate any single log file over 50 MB rather than deleting (keeps
    # today's file but stops one runaway file eating the disk).
    sudo find "$LOGDIR" -type f -size +50M -exec truncate -s 0 {} \; 2>/dev/null || true
  fi
done

# ── 4. systemd journal — keep last 7 days ───────────────────────────
log "Vacuuming systemd journal to 7 days ..."
sudo journalctl --vacuum-time=7d >/dev/null 2>&1 || true
sudo journalctl --vacuum-size=200M >/dev/null 2>&1 || true

# ── 5. OS caches / temp ─────────────────────────────────────────────
log "Clearing apt cache and old temp files ..."
sudo apt-get clean >/dev/null 2>&1 || true
sudo find /tmp -type f -atime +7 -delete 2>/dev/null || true
sudo find /var/tmp -type f -atime +7 -delete 2>/dev/null || true

# ── 6. Free memory: drop page cache, reclaim, ensure swap is on ─────
log "Freeing memory (sync + drop caches) ..."
sync
# Drop clean page cache/dentries/inodes. Safe: only reclaims cache, never
# in-use memory. Frees RAM so the pull/rollout has headroom.
echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null 2>&1 || true
# Make sure swap is active (the OOM safety net). If ec2-setup-ecr.sh ran,
# /swapfile exists; turn it on if it somehow got disabled.
if ! swapon --show | grep -q . && [ -f /swapfile ]; then
  sudo swapon /swapfile 2>/dev/null || true
fi

hr
echo "AFTER:"
df -h / | awk 'NR==1||/\/$/{print "  disk: "$0}'
free -h | awk '/Mem:/{print "  mem : total="$2" used="$3" free="$4" avail="$7}'
swapon --show 2>/dev/null | awk 'NR==1{print "  swap: "$0} NR==2{print "  swap: "$0}' || echo "  swap: (none)"
hr
echo "✓ Pre-deploy cleanup complete."
