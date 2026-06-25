# AWS Deployment — Hardening & Checklist

This pass closed the common reasons the stack "works locally but fails on AWS."
Nothing about the app logic changed — these are deployment-robustness fixes.

## What was fixed

1. **CORS no longer blocks login on AWS.**
   The bootstrap now writes `CORS_ORIGINS=*` by default, and the backend treats
   `*` as "allow any origin" (credentials off — auth uses a header token, not a
   cookie, so this is safe). This removes the classic trap where login works on
   `localhost` but fails when you open the app via the EC2 public IP/DNS because
   the origin wasn't in the allow-list. Tighten to your real domain later if you
   want.

2. **IMDSv2 support in `ec2-bootstrap.sh`.**
   Public-hostname detection now fetches an IMDSv2 token first (newer EC2
   instances enforce IMDSv2), falling back to IMDSv1 → `hostname -f` →
   `localhost`. Previously, on an IMDSv2-only instance this silently returned
   `localhost`.

3. **Database is no longer exposed to the internet.**
   `docker-compose.prod.yml` bound Postgres to `0.0.0.0:5432`, which a default
   EC2 security group can expose publicly. It now binds to `127.0.0.1:5432`
   only — reachable for local `psql`/admin from the instance, never from the
   internet. The app talks to the DB over the internal Docker network
   (`db:5432`) regardless. For remote DB access use an SSH tunnel:
   `ssh -L 5432:127.0.0.1:5432 user@host`.

4. **Backend survives a cold-start race with Postgres.**
   On `docker compose up`, Postgres can still be initializing when the backend
   boots. The backend now retries the DB connection (up to ~60s) before running
   migrations/seed instead of crash-looping and failing the deploy. (The compose
   `depends_on: db: service_healthy` is still there too — this is belt and
   suspenders.)

5. **Deploy won't die half-way on a full disk.**
   The workflow now removes old copies of our images, prunes the build cache,
   and **guards on free space (≥1.5 GB) before loading images** — failing early
   with a clear "grow your EBS volume" message instead of a corrupt half-load.

## First-time AWS setup (recap)

1. Launch Ubuntu 22.04+ EC2. **Recommend t3.small (2 GB) or larger**; on a
   t3.micro (1 GB) set `UVICORN_WORKERS=1` in `.env.production` to avoid the OOM
   killer. Give the root EBS volume **20-30 GB**.
2. Security Group inbound: allow **22 (SSH), 80 (HTTP), 443 (HTTPS)** only. Do
   NOT open 5432.
3. Run `bash ec2-bootstrap.sh` once (installs Docker, generates
   `.env.production` with random secrets, configures UFW).
4. Add GitHub repo secrets: `EC2_HOST`, `EC2_USER` (ubuntu), `EC2_SSH_KEY`.
5. Push to `main` — the workflow builds images on the runner and ships them to
   EC2 (no slow on-box build).
6. Open `http://<EC2-public-DNS>/` and log in with `admin / Admin@1234` —
   **change this password immediately** (Staff page or change-password).

## Verify a deploy succeeded
- `curl http://<host>/api/health` → `{"status":"healthy","database":"connected"}`
- `docker compose -f docker-compose.prod.yml ps` → all services up; `db` and
  `backend` healthy.
- If login fails, the login screen now shows the real reason (bad password,
  account locked, or "cannot reach the server"). See `LOGIN_TROUBLESHOOTING.md`.

## HTTPS (recommended before real use)
The app runs on HTTP by default. For a real deployment put it behind HTTPS —
either an AWS Application Load Balancer with an ACM certificate (simplest), or
Let's Encrypt/certbot with a 443 server block in `nginx/conf.d/default.conf`.
Until then, the admin password and guest data travel unencrypted.
