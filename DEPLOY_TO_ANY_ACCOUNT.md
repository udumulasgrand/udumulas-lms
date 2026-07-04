# Deploy the same source to any AWS account

This repo deploys to ANY AWS account by parameter. There is nothing
account-specific in the code — you point the pipeline at an account ID and a
target name, and it provisions and deploys there.

## One-time per account (bootstrap)

Do this once for each AWS account you want to deploy into. It creates the
GitHub OIDC trust, the deploy role, and that account's Terraform state backend.

```bash
# 1. Point your AWS CLI at the target account (admin creds for THAT account).
aws configure   # or export AWS_PROFILE=<that-account>

# 2. Create the trust + state backend in that account.
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply -var github_repo=OWNER/REPO

# It prints:
#   deploy_role_arn  = arn:aws:iam::<ACCOUNT>:role/udumulas-lms-gha-deploy
#   account_id       = <ACCOUNT>
#   tf_state_bucket  = udumulas-lms-tfstate-<ACCOUNT>
#   tf_lock_table    = udumulas-lms-tflock
```

That's the only step needing human AWS credentials. Everything after is the
pipeline with no static keys.

## One-time per target (a tfvars file)

A "target" is a named deployment (staging, production, dev, client-a, ...).
Each target has one tfvars file describing its sizing and DB details.

```bash
cp infra/envs/TEMPLATE.tfvars.example infra/envs/<target-name>.tfvars
# edit: environment = "<target-name>", CIDR, db_name, production_grade, etc.
git add infra/envs/<target-name>.tfvars && git commit && git push
```

## Deploy (repeatable, fully automated)

Actions → Pipeline → Run workflow:

| Input | Value |
|---|---|
| source | `infra`, `database`, `code`, or `all` |
| environment | your target name (matches the tfvars file) |
| aws_account_id | the 12-digit account to deploy into |
| infra_action | `plan` or `apply` |

The pipeline assumes that account's role via OIDC, provisions/updates infra,
runs DB migrations, deploys the app, and prints DB connection info — all in the
account you named. The SAME source can target a different account by just
changing `aws_account_id` (and using that account's target tfvars).

## What makes this account-agnostic

- Auth: GitHub OIDC assumes `arn:aws:iam::<ACCOUNT>:role/udumulas-lms-gha-deploy`.
  The account is the only variable — no stored keys.
- State: each account has its own `udumulas-lms-tfstate-<ACCOUNT>` bucket, so
  there's no shared/cross-account state wiring.
- Config: per-target tfvars; nothing hardcoded to one account.
- DB details: name/user/port come from the target's tfvars → Terraform → SSM →
  app + migrations + connection info.
- `production_grade` flag (not the target's name) controls multi-AZ, deletion
  protection, and final snapshots — so any target can be production-grade.
