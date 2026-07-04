# Migrating Udumula's Grand LMS to Amazon RDS

This moves the database off the EC2 box into Amazon RDS for PostgreSQL.
Doing so fixes the biggest cause of the random "sudden shutdown": Postgres
and your Docker builds were fighting over the same RAM, and when the box ran
out of memory the Linux OOM-killer terminated processes. With the DB on RDS,
the EC2 instance has more free memory, and your data survives even if the
instance is terminated.

Nothing about the application code changes — the app already connects via
`DATABASE_URL`. What changes is *where that URL points* and *which compose
file runs* (one without a local Postgres container).

---

## Files added in this update

| File | Purpose |
|------|---------|
| `docker-compose.rds.yml` | Production stack with **no** local `db` service; backend talks to RDS. |
| `.env.production.rds.example` | Env template with an RDS-style `DATABASE_URL`. |
| `migrate-to-rds.sh` | One-time, safe, idempotent data migration from the old container DB into RDS. |
| `.github/workflows/deploy.yml` | Updated: when repo secret `USE_RDS=true`, deploys the RDS stack and migrates against RDS. Original saved as `deploy.yml.bak`. |

---

## Part 1 — Create the RDS instance

Create **Amazon RDS for PostgreSQL** (Standard create → PostgreSQL — NOT
Aurora Serverless). Settings that matter:

- **Engine:** PostgreSQL 15 or 16 (matches the app; both support the
  `uuid-ossp` and `citext` extensions this app uses). No pgvector needed.
- **Instance class:** `db.t4g.micro` (free-tier eligible) or `db.t4g.small`.
- **Storage:** 20 GB gp3, enable autoscaling.
- **Authentication:** **Password authentication** (do NOT pick "IAM only" —
  the app logs in with username/password; IAM-only cannot be changed later
  and will block all connections).
- **Public access:** **No.**
- **VPC:** same VPC as your EC2 app server.
- **Initial database name:** `udumulas_lms`
- **Master username:** e.g. `lms_admin`; set a strong password. Prefer a
  password of only letters + digits so you don't have to URL-encode it in
  the connection string.

### Security group

On the RDS security group, add ONE inbound rule:
- Type: PostgreSQL, Port: 5432
- Source: your **EC2 instance's security group** (`sg-...`), not an IP,
  not `0.0.0.0/0`.

This means only the app server can reach the database.

When status is **Available**, copy the **endpoint** (looks like
`lms.abcd1234.us-east-1.rds.amazonaws.com`).

Your connection string is:
```
postgresql://lms_admin:YOURPASS@lms.abcd1234.us-east-1.rds.amazonaws.com:5432/udumulas_lms
```

---

## Part 2 — Migrate existing data (run on the EC2 box)

The RDS security group only allows the EC2 instance, so run these there.

```bash
cd /opt/udumulas-lms        # your APP_DIR
sudo apt-get install -y postgresql-client   # if psql isn't installed

# Make sure the OLD container DB is up so we can dump it:
docker compose -f docker-compose.prod.yml up -d db

# Run the migration (pass your RDS URL):
chmod +x migrate-to-rds.sh
./migrate-to-rds.sh 'postgresql://lms_admin:YOURPASS@lms.abcd1234.us-east-1.rds.amazonaws.com:5432/udumulas_lms'
```

The script dumps the container DB, restores it into RDS, and prints row
counts for `users`, `customers`, `bookings`, `checkins`, `invoices` on
**both** sides. **Confirm the counts match before continuing.** It deletes
nothing.

---

## Part 3 — Cut the app over to RDS

```bash
# 1. Put the RDS URL in .env.production (edit the DATABASE_URL line):
nano .env.production
#    DATABASE_URL=postgresql://lms_admin:YOURPASS@lms.abcd1234...:5432/udumulas_lms

# 2. Stop the old stack (this stops the local Postgres container):
docker compose -f docker-compose.prod.yml down

# 3. Start the RDS stack (no local db container):
docker compose -f docker-compose.rds.yml --env-file .env.production up -d --build

# 4. Verify:
docker compose -f docker-compose.rds.yml ps
curl -fsS http://localhost/api/health
```

Log in, view bookings, create a test booking — confirm it works against RDS.

---

## Part 4 — Remove the old local database (only after you're confident)

This closes the "split-database hazard" — the risk of the old container DB
and RDS both being alive and writes landing in two places.

```bash
# Find the pgdata volume:
docker volume ls | grep pgdata
# Remove it (name is typically <project>_lms_pgdata):
docker volume rm udumulas-lms_lms_pgdata
```

---

## Part 5 — Make CI/CD deploy against RDS

In your GitHub repo: **Settings → Secrets and variables → Actions → New
repository secret**:

- `USE_RDS` = `true`

Also ensure `.env.production` on the EC2 box has the RDS `DATABASE_URL`
(the workflow reads it there; it never commits secrets). From then on,
every push to `main` builds and deploys the RDS stack and runs `migrate.sql`
against RDS automatically.

To roll back to the bundled Postgres, delete the `USE_RDS` secret (or set it
to anything other than `true`) — the workflow falls back to
`docker-compose.prod.yml`.

---

## About the "sudden shutdown"

Moving to RDS is the structural fix, but also do these on the EC2 box, since
the OOM-killer was the direct cause:

```bash
# Add swap if there is none (single biggest anti-OOM fix):
swapon --show          # if this prints nothing, add swap:
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Confirm what killed things last time:
sudo dmesg | grep -i -E 'killed process|out of memory|oom'
```

On a 1 GB instance, keep `UVICORN_WORKERS=1` in `.env.production`.
