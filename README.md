# 🏨 Udumula's Grand Lodge Management System

Full-stack hotel management system: **React + FastAPI + PostgreSQL**  
Deployed on **AWS** with full CI/CD via **GitHub Actions**.

---

## 🏗 AWS Architecture (5 Users)

```
                                         ┌─────────────────────┐
GitHub Push → GitHub Actions CI/CD       │   AWS ap-south-1    │
                    │                    │                     │
             ┌──────┴──────┐             │  ┌─────────────┐   │
             │             │             │  │   CloudFront│   │
        Build Backend   Build Frontend   │  │  (HTTPS CDN)│   │
             │             │             │  └──────┬──────┘   │
          Push to ECR   Sync to S3 ──────┼─────────┘          │
             │                           │  ┌─────────────┐   │
        Deploy to          ┌─────────────┼─▶│  S3 Bucket  │   │
        App Runner ────────┼─────────────┼─▶│  (Frontend) │   │
                           │             │  └─────────────┘   │
                           │             │                     │
                    ┌──────▼──────┐      │  ┌─────────────┐   │
                    │ App Runner  │      │  │    RDS      │   │
                    │ (FastAPI)   │──────┼─▶│ PostgreSQL  │   │
                    │ 0.25vCPU   │      │  │ db.t3.micro │   │
                    └─────────────┘      │  └─────────────┘   │
                                         └─────────────────────┘

Estimated Cost: ~$35–50/month  |  Max Users: 5  |  Region: Mumbai (ap-south-1)
```

**Why these services?**
| Service | Purpose | Cost/month |
|---|---|---|
| App Runner | Backend FastAPI container — managed, auto-SSL, auto-scale | ~$15 |
| RDS t3.micro | PostgreSQL database — managed backups | ~$15 |
| S3 + CloudFront | React frontend — global CDN, HTTPS | ~$2 |
| ECR | Docker image registry | Free (500MB) |
| **Total** | | **~$32/month** |

---

## 🚀 One-Time Infrastructure Setup (First time only)

### Prerequisites
- AWS CLI installed and configured (`aws configure`)
- Account ID: `825187894930` (ap-south-1 region)

```bash
# Deploy entire AWS infrastructure in one command
chmod +x infra/deploy.sh
./infra/deploy.sh
```

This creates: VPC, RDS, ECR, S3 (frontend + uploads), CloudFront, IAM roles, SSM secrets.

Then add the printed values as **GitHub Secrets** at:  
`https://github.com/rameshreddygovindu5-bit/udumulas-lms/settings/secrets/actions`

| Secret | Description |
|---|---|
| `AWS_ACCESS_KEY_ID` | From deploy script output |
| `AWS_SECRET_ACCESS_KEY` | From deploy script output |
| `DATABASE_URL` | `postgresql://lms_user:PASSWORD@RDS_HOST:5432/udumulas_lms` |
| `JWT_SECRET_KEY` | 32+ random chars |
| `APP_RUNNER_ECR_ROLE_ARN` | From deploy script output |
| `BACKEND_URL` | App Runner URL (after first CI/CD run) |
| `FRONTEND_URL` | CloudFront URL from deploy script |
| `CLOUDFRONT_DISTRIBUTION_ID` | From AWS Console → CloudFront |

---

## 🔄 Auto-Deployment (Every commit to main)

```
git push origin main
       ↓
GitHub Actions automatically:
  1. 🧪 Runs tests & lint
  2. 🐳 Builds Docker image → pushes to ECR
  3. 🚀 Deploys backend to App Runner (~2 min)
  4. 🌐 Builds React → uploads to S3 → invalidates CloudFront (~1 min)
```

**Check deployments:** `https://github.com/rameshreddygovindu5-bit/udumulas-lms/actions`

---

## 💻 Local Development

```bash
# Start everything with Docker Compose
docker-compose up --build

# Or manual setup:
cd backend && python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

cd frontend && npm install --legacy-peer-deps && npm run dev -- --port 3000
```

Open: http://localhost:3000  
Login: `admin` / `Admin@1234`

---

## 📋 Modules

| Module | URL | Features |
|---|---|---|
| Dashboard | `/dashboard` | Live KPIs, room grid, occupancy |
| Rooms | `/rooms` | 21-room grid, check-in, status |
| Check-ins | `/checkins` | Active/overdue/all, checkout, invoice PDF |
| Customers | `/customers` | Profiles, VIP, blacklist, history |
| Alerts | `/alerts` | SMS/Email log, retry, send custom |
| Reports | `/reports` | Revenue, occupancy charts, Excel/PDF export |
| Import | `/import` | Bulk Excel/CSV import with column mapping |
| Settings | `/settings` | Hotel branding, tariff, SMS/Email config |
| Users | `/users` | Staff management (admin only) |

---

## 🔔 Alert System

Three levels must all pass for an alert to send:
1. **Global toggle** — `sms_enabled` / `email_enabled` in Settings
2. **Guest preference** — Collected at check-in (yes/no)
3. **Config complete** — Twilio or SMTP credentials configured

All events logged to alerts table: `sent | failed | skipped | pending`

---

## 🏠 Room Layout

| Floor | Rooms | Type | Rate |
|---|---|---|---|
| 1 | 101, 114 | Deluxe AC | ₹1,800/night |
| 1 | 102, 103, 106, 113 | AC | ₹1,200/night |
| 1 | 104–112 (non-AC) | Non-AC | ₹800/night |
| 2 | 201, 202 | Deluxe AC | ₹1,800/night |
| 2 | 203, 205 | AC | ₹1,200/night |
| 2 | 204, 206 | Non-AC | ₹800/night |
| 3 | 301 | House | ₹2,500/night |

---

## 🔐 Security

- JWT Bearer tokens (8h expiry, configurable)
- bcrypt password hashing (rounds=12)
- 5 failed login attempts → 15-min lockout
- Role-based access: admin vs staff
- Sensitive settings masked in API responses
- HTTPS enforced via CloudFront + App Runner

---

## 🐛 Troubleshooting

| Problem | Solution |
|---|---|
| App Runner can't connect to RDS | Ensure RDS Security Group allows port 5432 from App Runner egress IPs |
| Frontend shows blank page | Check CloudFront error pages are configured (403/404 → index.html) |
| Uploads not persisting | App Runner is stateless — configure S3 uploads bucket in Settings |
| GitHub Actions auth fails | Verify `AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY` secrets are set |

---

**API Docs (local):** http://localhost:8000/docs  
**GitHub:** https://github.com/rameshreddygovindu5-bit/udumulas-lms
