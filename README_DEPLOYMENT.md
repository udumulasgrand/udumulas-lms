# Udumula's Grand LMS — deployment & infrastructure

This repo deploys the app to **any AWS account by parameter**, fully automated,
with no static credentials. Start here, then follow the guides below.

## Documentation map

| Doc | What it covers |
|---|---|
| `DEPLOY_TO_ANY_ACCOUNT.md` | The main guide: bootstrap an account, add a target, deploy. Start here. |
| `PRODUCTION_ARCHITECTURE.md` | How the whole system fits together and the decisions behind it. |
| `infra/README.md` | Terraform layout, modules, safety checks, multi-account model. |
| `db/README.md` | Versioned database migrations and how to connect from your laptop. |

## The one workflow you use

Actions → **Pipeline** → Run workflow:

| Input | Meaning |
|---|---|
| `source` | `infra`, `database`, `code`, or `all` — what to run |
| `environment` | your target name (must have a matching `infra/envs/<name>.tfvars`) |
| `aws_account_id` | the 12-digit account to deploy into |
| `infra_action` | `plan` (preview) or `apply` |

Order when `source = all`: **infra → database → code**. Tests run first and gate
everything.

## First-time setup (once per account)

```bash
# admin creds for the target account, then:
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply -var github_repo=OWNER/REPO
```
Creates the GitHub OIDC trust, the deploy role, and that account's Terraform
state backend. This is the only step needing human AWS credentials.

## Key properties

- **Any account by parameter** — OIDC assumes `arn:aws:iam::<ACCOUNT>:role/udumulas-lms-gha-deploy`; no static keys.
- **One deployment per account** — each account has its own state bucket
  (`udumulas-lms-tfstate-<account-id>`); no cross-account wiring.
- **Nothing hardcoded** — DB name/user/port, sizing, CORS all come from the
  target's tfvars → Terraform → SSM → app + migrations + connection info.
- **Tested** — `backend/tests/` runs in CI and gates every deploy.
- **Safe DB changes** — versioned migrations in `db/migrations/`, applied once
  each; the app does not auto-migrate in deployed environments.

## Before your first real run

Run the pipeline with `source = infra` and `infra_action = plan` first, and read
the preview. The static checks and tests here are thorough, but the first
`plan` against a live account is what confirms account-specific realities
(service quotas, region/engine availability).
