# Production Architecture — Two Environments (prod + non-prod)

This document describes the target setup for Udumula's Grand LMS and how to
stand it up. The design goal: **prod and non-prod are identical**, deploys are
**fully automated** (no manual steps after `git push`), and the recurring
**OOM "sudden shutdown" is eliminated** by never building on the server.

---

## Why the old setup kept breaking

Everything ran on one small EC2 box: Postgres, backend, frontend, AND the
Docker image builds. A deploy would spike memory during the build, the Linux
OOM-killer would fire, and it killed whatever was handy — often Postgres or
sshd — which showed up as "sudden shutdown" and "broken pipe". The fix is
architectural, not another patch: **move the database to RDS, and move image
builds off the server.**

---

## The architecture

```
                     GitHub repo
                develop │        │ main
                        ▼        ▼
                   GitHub Actions (builds image ONCE)
                        │
                    Amazon ECR  (registry: one image, tags: staging / prod / <sha>)
                    │                        │
             pull :staging             pull :prod
                    ▼                        ▼
          EC2 NON-PROD (t3.small)    EC2 PROD (t3.medium)
           pull + run only            pull + run only
                    │                        │
                    ▼                        ▼
          RDS NON-PROD (micro)       RDS PROD (small)
```

| Concern | Non-prod | Prod ||---------|----------|------|
| EC2 | t3.small (2 GB) | t3.medium (4 GB) |
| RDS | db.t4g.micro | db.t4g.small |
| Branch that deploys it | `develop` | `main` |
| Image tag | `staging` | `prod` |
| Domain | staging.your-domain | your-domain |

Everything else — compose file, deploy steps, app image — is identical.

---

## Files in this update

| File | Purpose |
|------|---------|
| `docker-compose.deploy.yml` | Env-agnostic stack; PULLS images from ECR, no build, no local DB. Same file both environments. |
| `.env.staging.example` / `.env.production.example.v2` | Per-box env templates (same shape, different values). |
| `.github/workflows/deploy-v2.yml` | Build-once → push to ECR → deploy to the env matching the branch. |
| `ec2-setup-ecr.sh` | One-time per box: installs AWS CLI, adds swap, sets up automatic ECR login. |
| `migrate-to-rds.sh` | One-time data migration from an existing container DB into RDS (per env). |

---

## One-time setup

### 1. Two RDS instances

Create `lms-prod` and `lms-staging` (Amazon RDS for PostgreSQL — NOT Aurora
Serverless). For each: **Password authentication**, **in your VPC**, **not
public**, initial DB `udumulas_lms`. Security group allows 5432 only from the
matching EC2's security group. (Full RDS steps are in `RDS_MIGRATION_GUIDE.md`.)

### 2. Two EC2 instances

Launch `lms-prod` (t3.medium) and `lms-staging` (t3.small), Ubuntu.

**Attach an IAM role** to each with policy
`AmazonEC2ContainerRegistryReadOnly`. This lets the box pull from ECR with no
stored credentials and nothing to rotate — the clean, no-manual-intervention
way.

Then on each box:

```bash
# base bootstrap (docker, firewall) — existing script
sudo bash ec2-bootstrap.sh

# new: aws cli + swap + automatic ECR login
sudo AWS_REGION=us-east-1 AWS_ACCOUNT_ID=123456789012 bash ec2-setup-ecr.sh

# put the env file in place and fill it in
sudo mkdir -p /opt/udumulas-lms
sudo cp .env.production.example.v2 /opt/udumulas-lms/.env   # (or .env.staging.example on staging)
sudo nano /opt/udumulas-lms/.env                            # set DATABASE_URL, JWT_SECRET_KEY, domain
```

### 3. Migrate existing data into each RDS (if you have data to move)

On the box that currently holds data, run `migrate-to-rds.sh` with that
environment's RDS URL, confirm the row counts match, then it's done. See
`RDS_MIGRATION_GUIDE.md`.

### 4. GitHub configuration

**Secrets → Actions (shared):**
- `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` — an IAM user allowed to push
  to ECR (used only by the runner, not the boxes).
- `AWS_REGION` (e.g. `us-east-1`), `AWS_ACCOUNT_ID`.

**Environments** (Settings → Environments) — create `staging` and
`production`. Put per-box secrets in each:
- `EC2_HOST`, `EC2_USER` (`ubuntu`), `EC2_SSH_KEY`.

For `production`, enable **Required reviewers** if you want a human to approve
prod deploys — the workflow already targets the GitHub environment, so this
gates prod automatically while staging stays fully automatic.

---

## The deploy flow (automatic)

- Push to **`develop`** → builds images, pushes `:staging` + `:<sha>` to ECR,
  deploys to the staging box, runs RDS migrations, health-checks.
- Push to **`main`** → same, but `:prod` + `:<sha>` and the production box.
- **Manual:** Actions → run workflow → choose environment.

No SSH, no building on the box, no manual migration. The box only pulls and
runs, which is why memory stays flat and the shutdowns stop.

### Every deploy frees disk and memory first

Before pulling the new image, the workflow runs `pre-deploy-cleanup.sh` on the
box (synced automatically). It:

- Prunes unused Docker images, stopped containers, dangling volumes, and build
  cache. Named app volumes (`lms_uploads`, `lms_logs`, `lms_backups`) and
  running containers are never touched.
- Rotates logs, keeping only the last 7 days — Docker container json logs, the
  app log dir, and the systemd journal. Any single log file over 50 MB is
  truncated (not deleted) so a running container's file handle stays valid.
- Clears apt caches and old `/tmp` files.
- Frees memory: `sync` + drop page cache, and ensures swap is on.
- Prints disk + memory before and after so each run shows the headroom gained.

This guarantees a deploy never fails from a full disk and never trips the
OOM-killer mid-rollout.

ECR is kept lean too: a lifecycle policy expires untagged images after 3 days
and keeps only the last 15 tagged images per repository.

### Automatic rollback

The box runs the immutable `:<git-sha>` image, and the deploy step saves the
previously running tags to `.env.prev`. If the backend never becomes healthy
or the external health check fails, the `Roll back on failure` step restores
the previous image and re-rolls the stack, so a bad release self-heals instead
of leaving the site down. The workflow still reports failure so you know to
investigate.

### Rollback

Every deploy also tags the image with the git SHA. To roll back, on the box
edit `/opt/udumulas-lms/.env` to point `BACKEND_IMAGE`/`FRONTEND_IMAGE` at a
previous `:<sha>` tag and run:

```bash
cd /opt/udumulas-lms
docker compose -f docker-compose.deploy.yml --env-file .env pull
docker compose -f docker-compose.deploy.yml --env-file .env up -d --no-build
```

---

## Customer uploads live in S3, not on the box

ID proofs and signatures are customer DATA and must survive an instance dying.
They are stored in Amazon S3, not on the EC2 disk.

- The app writes and reads all uploads through `backend/app/storage.py`, which
  has two backends selected by `STORAGE_BACKEND`: `local` (dev) or `s3` (prod).
- The database stores the same relative key (`id_proofs/…`, `signatures/…`) in
  both cases, so no schema or frontend change is needed.
- Files are encrypted at rest (SSE-AES256) and served only to authenticated
  staff through `/api/files`, exactly as before.

### One-time S3 setup

1. Create two private buckets (or one bucket with `prod/` and `staging/`
   prefixes): e.g. `udumulas-lms-prod-uploads`, `udumulas-lms-staging-uploads`.
   Block all public access. Enable default encryption and versioning.
2. Give each EC2 instance's IAM role S3 access to its bucket, in ADDITION to
   the ECR read permission — `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject`,
   `s3:ListBucket` on that bucket/prefix only.
3. Migrate any existing files off the box before switching:
   ```bash
   S3_BUCKET=udumulas-lms-prod-uploads S3_PREFIX=prod/ AWS_REGION=us-east-1 \
     bash migrate-uploads-to-s3.sh
   ```
4. Set in `/opt/udumulas-lms/.env`: `STORAGE_BACKEND=s3`, `S3_BUCKET=…`,
   `S3_PREFIX=…`, `AWS_REGION=…`, then redeploy.
5. Verify a customer's ID proof loads in the app, THEN it's safe to let the
   local uploads volume go.

### Why the pre-deploy cleanup never touches uploads

Two different things are called "images". The cleanup prunes unused **Docker
images** (application code packages) only. **Customer uploads** are never
touched — with S3 they aren't even on the box, and in local mode they live in
the `lms_uploads` named volume, which is always attached to a running container
so `docker volume prune` (dangling-only) skips it.

## Production hardening checklist

- [ ] RDS automated backups on, 7+ day retention, both environments.
- [ ] Move `JWT_SECRET_KEY`, DB password, API keys into AWS Secrets Manager or
      SSM Parameter Store (next step beyond the `.env` file).
- [ ] TLS via a free ACM cert on a load balancer, or certbot on the box.
- [ ] Different `JWT_SECRET_KEY` and admin password per environment.
- [ ] **Rotate the EC2 private key that leaked in an earlier zip.**
- [ ] Remove the risky MTU-clamp block from the old deploy script (it can
      sever the SSH session mid-deploy). The new workflow does not include it.
- [ ] CloudWatch alarm on EC2 memory + RDS CPU/connections.

---

## What to do later (Phase 2)

When you want to stop maintaining the EC2 boxes entirely, move the *run*
layer to **ECS Fargate** — same ECR images, same RDS, but AWS runs the
containers, restarts them on failure, and does zero-downtime rolling deploys
natively. Nothing built here is wasted: the images, registry, and database
carry straight over.

---

## Gated promotion: staging → approval → production

`release.yml` (on push to `main`) is the production promotion pipeline:

1. `build-and-push` builds both images once and pushes the immutable `:sha`
   tag to ECR.
2. `deploy-staging` calls the reusable deploy workflow for staging — no
   approval, flows automatically, runs health checks.
3. `deploy-production` calls the same reusable workflow for production. Because
   it targets the `production` GitHub environment, it **pauses for manual
   approval** if that environment has Required Reviewers enabled. The approver
   sees every component (image tags, region, resolved bucket, RDS endpoint, SSM
   prefix) printed in the run summary before clicking Approve. It then deploys
   the SAME image staging just proved healthy — no rebuild.

If any staging step fails, production never runs. If a production step fails,
the reusable workflow auto-rolls-back to the previous image.

### One-time setup for the approval gate

GitHub → Settings → Environments → `production` → enable "Required reviewers"
and add yourself (and anyone else who should approve prod). Leave `staging`
without reviewers so it flows automatically. That single setting is what turns
`deploy-production` into a paused, approval-gated step — no scripting needed.

### Which workflow runs when

- push to `develop` → `deploy-v2.yml` → fast staging deploy.
- push to `main` → `release.yml` → staging, then approval, then production.
- manual → run `release.yml` and choose `staging_only` or `full`.

The reusable deploy logic lives in `deploy-reusable.yml` so staging and prod use
byte-for-byte identical steps — the only difference is the environment name and
the values Terraform resolved for it.

---

## Review fixes (this pass)

A full review surfaced and fixed the following:

1. CORS_ORIGINS was declared and set per-environment but never reached the app
   (it would silently fall back to "*", allowing any origin). It is now a
   Terraform output injected into the generated `.env` for both environments.
2. The RDS `final_snapshot_identifier` used `timestamp()`, which changes on
   every plan and forced perpetual diffs. Replaced with a stable `random_id`.
3. The original `deploy.yml` (which built images ON the EC2 box — the cause of
   the OOM shutdowns) still triggered on `main` and collided with `release.yml`,
   causing a double deploy. Removed it; `release.yml` (main) and `deploy-v2.yml`
   (develop) now own deployment with no overlap.
4. HTTPS/TLS was unimplemented (nginx listened on 80 only; port 443 was exposed
   but unused). Added an optional, automatable TLS path — see below.

## HTTPS / TLS

The app serves HTTP out of the box. To enable HTTPS on a domain:

1. Point your domain's DNS A record at the box's public IP (from
   `terraform output app_public_ip`).
2. On the box, in the app dir:
   ```bash
   DOMAIN=lms.example.com EMAIL=you@example.com bash scripts/enable-tls.sh
   ```
   It obtains a Let's Encrypt certificate via the ACME webroot nginx already
   serves, drops in an HTTPS server block, redirects HTTP→HTTPS, and reloads
   nginx. Ports 80 and 443 are already open in the Terraform security group.
3. Set up renewal (cron/systemd) with:
   ```bash
   docker run --rm -v lms_certs:/etc/letsencrypt -v lms_certbot_web:/var/www/certbot \
     certbot/certbot renew
   ```

For a fully managed alternative, put an Application Load Balancer with an ACM
certificate in front — that moves TLS termination off the box entirely and is
the natural pairing with the Phase 2 ECS Fargate move.

---

## Pipeline source selector + automated tests (this pass)

### Pick what to run: infra / code / both

`pipeline.yml` is a single manual entry point (Actions → Pipeline → Run
workflow) with a `source` dropdown:

- `infra` → runs Terraform only (plan or apply) — no application deploy.
- `code`  → builds and deploys the application only — no infra changes.
- `both`  → infra first, then build + deploy the app.

Plus `environment` (staging/production) and `infra_action` (plan/apply). This
gives you the "if infra then infra-only; if deploy then code-only" control you
asked for, all automated — no manual server steps.

The automatic workflows still exist alongside it:
- push `develop` → `deploy-v2.yml` (fast staging)
- push `main` → `release.yml` (staging → approval → production)

### Automated tests gate every deploy

`tests.yml` runs the pytest suite (`backend/tests/`) and Terraform validation.
It is a required dependency of every deploy path — `release.yml`, `deploy-v2.yml`,
and `pipeline.yml` all run it first, so a failing test blocks deployment.

Test coverage (28 cases):
- `test_storage.py` — the storage layer for customer KYC files, both local and
  S3 (moto-mocked) backends: round-trips, deletes, missing-file handling, path-
  traversal blocking, content-type detection, S3 prefixing.
- `test_config_loader.py` — SSM secret loading: no-op in local dev, loads
  params when configured, never clobbers a pre-set env var, uses decryption.
- `test_app_smoke.py` — app imports and starts, health endpoint responds,
  unknown routes 404, protected file routes require auth, CORS parsing.

Run locally with:
```bash
cd backend && pip install -r requirements.txt && pytest tests/ -q
```

---

## Database as a pipeline stage (this pass)

The pipeline `source` selector is now `infra | database | code | all`:

- `infra` → Terraform only
- `database` → apply schema migrations only
- `code` → build + deploy only
- `all` → infra → database → code, in that order

### Versioned migrations replace the scattered approach

Before, schema changes happened in three places (app `create_all`, app
`auto_migrate`, and a hand-run `migrate.sql`). Now there is one system:
ordered files in `db/migrations/` applied exactly once by `db/run-migrations.sh`
and tracked in a `schema_migrations` table. The deployed app runs with
`DB_AUTO_MIGRATE=false` so it never races the pipeline; local dev still
auto-migrates for zero-setup development.

### Connection info handed back automatically

After the database stage, the pipeline prints connection details to the run
summary — endpoint, port, db name, user, where the password lives (SSM), and
the SSH-tunnel command to reach the private RDS from your laptop. No hunting
for values.

---

## Full parameterization of database details (this pass)

Every database detail now comes from ONE source (Terraform) and flows
everywhere automatically — nothing is hardcoded:

- Database name, username, port, engine version, instance class, storage, and
  backup retention are all Terraform variables, set per environment in
  `infra/envs/*.tfvars` (staging uses `udumulas_lms_staging`, prod uses
  `udumulas_lms`).
- Terraform assembles the full `DATABASE_URL` from those values and the
  generated password, and writes it to SSM.
- The migration runner and the app both read `DATABASE_URL` from SSM — so they
  automatically use whatever name/user/port Terraform set.
- The pipeline's connection-info output reads `db_name`, `db_username`,
  `db_port`, and `rds_endpoint` from Terraform outputs — the "how to connect
  from your laptop" recipe shows the REAL values for that environment, with no
  hardcoded literals.

To change any database detail, edit the tfvars and run the pipeline with
`source = infra` (then `database`). The change propagates to SSM, the migration
runner, the app, and the connection-info output with no other edits.

### The whole chain (single source of truth)

```
infra/envs/<env>.tfvars   (db_name, db_username, ...)
        │
        ▼  terraform apply
RDS instance + DATABASE_URL assembled in the database module
        │
        ▼  written to SSM as SecureString
/udumulas-lms/<env>/DATABASE_URL
        │
        ├──► migration runner (db/run-migrations.sh) reads it
        ├──► app (config_loader.py) reads it at startup
        └──► pipeline connection-info reads db_name/user/port from TF outputs
```
