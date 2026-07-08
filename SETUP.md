# Udumula's Grand LMS — Setup & Deployment

Everything is scripted. No AWS console clicking, no manual `docker login`.

## One-time setup (per AWS account)

In **AWS CloudShell** (signed into the target account), with the GitHub CLI
installed and logged in (`gh auth login`):

```bash
export GITHUB_REPO="rameshreddygovindu5-bit/udumulas-lms"
export AWS_REGION="ap-south-1"
bash scripts/setup-everything.sh
```

This single script:
1. Bootstraps AWS — creates the GitHub OIDC provider, the `udumulas-lms-gha-deploy`
   role, and the Terraform state bucket + lock table.
2. Generates an SSH keypair for the app server (if you don't have one).
3. Sets all GitHub repo variables and secrets (account, region, SSH keys,
   JWT secret, admin password — strong values auto-generated).
4. Creates the six approval environments.

After it runs, add yourself as a **Required reviewer** on each `approve-*`
environment (Settings → Environments) — that's the only UI step, and only if
you want per-stage approvals.

## Deploying

Just push, or run the pipeline manually (Actions → Pipeline → Run). It runs:

```
resolve → test → validate → build → infra → database → deploy
```

Each stage waits for your approval (if you set reviewers). Reject any stage
to stop. Everything else — OIDC auth, ECR login, image build/push, Terraform,
DB migrations, container roll-out, health checks, auto-rollback — is automatic.

## Recovery scripts (rarely needed)

- `scripts/force-reset.sh` — clears Terraform state + orphaned resources +
  DynamoDB digest, for a clean rebuild (e.g. after a region change).
- `scripts/cleanup-leftovers.sh` — removes resources that exist in AWS but not
  in state (the "already exists" errors).

## Connecting to the database

RDS is private. From the app EC2 box (the only host allowed in):

```bash
ssh -i udumulas-key ubuntu@<APP_IP>
docker run --rm -it postgres:16-alpine psql "$(aws ssm get-parameter \
  --name /udumulas-lms/production/DATABASE_URL --with-decryption \
  --query Parameter.Value --output text --region ap-south-1)"
```

Or via SSH tunnel from your laptop (for pgAdmin/DBeaver): tunnel local 5433 →
RDS:5432 through the app box, then connect to localhost:5433.
