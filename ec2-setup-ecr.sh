#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════════
#  ec2-setup-ecr.sh  —  run ONCE on each EC2 box (prod and non-prod).
#
#  Prepares a box for the ECR-pull architecture:
#    1. Installs the AWS CLI (needed to authenticate Docker to ECR).
#    2. Adds swap (the direct anti-OOM safety net).
#    3. Installs a systemd timer that keeps Docker logged in to ECR
#       (ECR tokens expire every 12h; this refreshes automatically so
#       deploys never fail on an expired token — no manual intervention).
#
#  PREREQUISITE: attach an IAM ROLE to the instance with ECR read
#  permission (AmazonEC2ContainerRegistryReadOnly). That is the
#  no-secrets, no-rotation way to let the box pull images. See the guide.
#
#  Usage:  sudo AWS_REGION=us-east-1 AWS_ACCOUNT_ID=123456789012 bash ec2-setup-ecr.sh
# ════════════════════════════════════════════════════════════════════
set -euo pipefail

: "${AWS_REGION:?Set AWS_REGION, e.g. AWS_REGION=us-east-1}"
: "${AWS_ACCOUNT_ID:?Set AWS_ACCOUNT_ID, e.g. AWS_ACCOUNT_ID=123456789012}"
APP_USER="${APP_USER:-ubuntu}"
ECR_REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

echo "▶ 1/3 Installing AWS CLI ..."
if ! command -v aws >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y unzip curl
  curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-$(uname -m).zip" -o /tmp/awscliv2.zip
  unzip -q -o /tmp/awscliv2.zip -d /tmp
  /tmp/aws/install --update
fi
aws --version
echo "   ✓ AWS CLI ready"

echo "▶ 2/3 Ensuring swap exists (anti-OOM) ..."
if ! swapon --show | grep -q .; then
  fallocate -l 4G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  # Prefer RAM; only use swap under real pressure.
  sysctl -w vm.swappiness=10 >/dev/null
  grep -q 'vm.swappiness' /etc/sysctl.conf || echo 'vm.swappiness=10' >> /etc/sysctl.conf
  echo "   ✓ 4G swap added"
else
  echo "   ✓ swap already present"
fi

echo "▶ 3/3 Installing ECR auto-login timer ..."
# Login script
cat > /usr/local/bin/ecr-login.sh <<EOF
#!/usr/bin/env bash
set -e
aws ecr get-login-password --region ${AWS_REGION} \\
  | docker login --username AWS --password-stdin ${ECR_REGISTRY}
EOF
chmod +x /usr/local/bin/ecr-login.sh

# systemd service + timer (refresh every 8h; tokens last 12h)
cat > /etc/systemd/system/ecr-login.service <<'EOF'
[Unit]
Description=Refresh Docker auth to Amazon ECR
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/ecr-login.sh
EOF

cat > /etc/systemd/system/ecr-login.timer <<'EOF'
[Unit]
Description=Periodically refresh Docker ECR login

[Timer]
OnBootSec=1min
OnUnitActiveSec=8h
Persistent=true

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now ecr-login.timer
# Do an immediate login so the box is ready right now.
/usr/local/bin/ecr-login.sh && echo "   ✓ Logged in to ECR and timer enabled"

echo
echo "════════════════════════════════════════════════════════════════"
echo " Done. This box can now pull images from:"
echo "   ${ECR_REGISTRY}"
echo " Next: put a filled-in .env at /opt/udumulas-lms/.env, then push to"
echo " the matching branch to trigger a deploy."
echo "════════════════════════════════════════════════════════════════"
