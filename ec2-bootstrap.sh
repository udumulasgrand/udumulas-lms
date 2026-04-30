#!/usr/bin/env bash
# ════════════════════════════════════════════════════════════════════
#  EC2 BOOTSTRAP for Udumula's Grand LMS
#  Run ONCE on a fresh Ubuntu 22.04 EC2 instance to set up everything
#  needed for the GitHub Actions auto-deploy workflow.
#
#  Usage on the EC2 instance (as ubuntu user):
#      curl -fsSL https://raw.githubusercontent.com/<your-repo>/main/ec2-bootstrap.sh | bash
#  OR copy this file over and run:
#      bash ec2-bootstrap.sh
#
#  After this runs, push to main on GitHub → it auto-deploys.
# ════════════════════════════════════════════════════════════════════
set -euo pipefail

APP_DIR="/opt/udumulas-lms"
APP_USER="${SUDO_USER:-ubuntu}"

echo "════════════════════════════════════════════════════════════"
echo "  Udumula's Grand LMS — EC2 Bootstrap"
echo "════════════════════════════════════════════════════════════"

# 1. System update + base packages
echo ""
echo ">> [1/6] Updating system packages..."
sudo apt-get update -y
sudo apt-get install -y curl ca-certificates gnupg lsb-release ufw rsync git \
                        nginx certbot python3-certbot-nginx
sudo systemctl stop nginx
sudo systemctl disable nginx

# 2. Install Docker (official)
if ! command -v docker > /dev/null 2>&1; then
  echo ""
  echo ">> [2/6] Installing Docker..."
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
       https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
       | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo usermod -aG docker "$APP_USER"
  echo "   ✓ Docker installed; $APP_USER added to docker group (re-login required)"
else
  echo ">> [2/6] Docker already installed ✓"
fi

# 3. App directory
echo ""
echo ">> [3/6] Creating app directory at $APP_DIR ..."
sudo mkdir -p "$APP_DIR"
sudo chown -R "$APP_USER":"$APP_USER" "$APP_DIR"
mkdir -p "$APP_DIR/nginx/conf.d" "$APP_DIR/nginx/certs"

# 4. Generate .env.production from template if not present
if [ ! -f "$APP_DIR/.env.production" ]; then
  echo ""
  echo ">> [4/6] Generating .env.production..."
  POSTGRES_PASSWORD=$(openssl rand -hex 24)
  JWT_SECRET=$(openssl rand -hex 48)
  cat > "$APP_DIR/.env.production" <<EOF
# ──────────── Auto-generated; DO NOT COMMIT to git ────────────
POSTGRES_USER=lms
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
POSTGRES_DB=udumulas_lms
DATABASE_URL=postgresql://lms:${POSTGRES_PASSWORD}@db:5432/udumulas_lms

JWT_SECRET_KEY=${JWT_SECRET}
DEFAULT_ADMIN_PASSWORD=Admin@1234

# Set this to YOUR domain or EC2 public DNS comma-separated
CORS_ORIGINS=http://localhost,https://your-domain.example.com

# Frontend reads VITE_API_URL at build time — leave as /api for nginx routing
VITE_API_URL=/api

TZ=Asia/Kolkata
EOF
  chmod 600 "$APP_DIR/.env.production"
  echo "   ✓ Wrote $APP_DIR/.env.production"
  echo "   ⚠ Edit CORS_ORIGINS to match your real domain before first deploy."
else
  echo ">> [4/6] .env.production already exists ✓"
fi

# 5. Nginx vhost
NGINX_CONF="$APP_DIR/nginx/conf.d/default.conf"
if [ ! -f "$NGINX_CONF" ]; then
  echo ""
  echo ">> [5/6] Writing nginx vhost..."
  cat > "$NGINX_CONF" <<'EOF'
# Reverse proxy for Udumula's Grand LMS
upstream lms_backend  { server backend:8000; }
upstream lms_frontend { server frontend:80;  }

server {
    listen 80 default_server;
    server_name _;
    client_max_body_size 25M;

    # API + uploads
    location /api/ {
        proxy_pass http://lms_backend/api/;
        proxy_http_version 1.1;
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-Id      $request_id;
        proxy_read_timeout 60s;
    }
    location /uploads/ {
        proxy_pass http://lms_backend/uploads/;
        proxy_set_header Host $host;
    }
    location /docs       { proxy_pass http://lms_backend/docs; }
    location /openapi.json { proxy_pass http://lms_backend/openapi.json; }
    location /health     { proxy_pass http://lms_backend/health; access_log off; }

    # Frontend (Vite-built static via the frontend container)
    location / {
        proxy_pass http://lms_frontend/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
EOF
  echo "   ✓ Wrote $NGINX_CONF"
else
  echo ">> [5/6] Nginx vhost already exists ✓"
fi

# 6. Firewall
echo ""
echo ">> [6/6] Configuring firewall..."
sudo ufw allow OpenSSH > /dev/null
sudo ufw allow 80/tcp > /dev/null
sudo ufw allow 443/tcp > /dev/null
sudo ufw --force enable > /dev/null
echo "   ✓ UFW: ssh, 80, 443 allowed"

cat <<EOF

════════════════════════════════════════════════════════════
  Bootstrap complete!

  Next steps:

  1. Add these GitHub repository secrets:
        EC2_HOST       ← your EC2 public DNS or IP
        EC2_USER       ← $APP_USER
        EC2_SSH_KEY    ← contents of the private key matching the
                         pubkey in ~/.ssh/authorized_keys on EC2

  2. (Optional) For HTTPS:
        sudo certbot --nginx -d your-domain.example.com

  3. Edit $APP_DIR/.env.production and set:
        CORS_ORIGINS  to your real domain(s)

  4. Push to the main branch — GitHub Actions will auto-deploy.

  5. (First time only, manual deploy):
        cd $APP_DIR
        # ... rsync files ...
        docker compose -f docker-compose.prod.yml --env-file .env.production up -d

  Default admin login: admin / Admin@1234   ← CHANGE IT IMMEDIATELY
════════════════════════════════════════════════════════════
EOF
