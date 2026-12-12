# Setup: local machine, Supabase, AWS and coniferwealth.in

This is the order to do things in. Every secret lives in exactly one of three places:

| Where the code runs | Where its secrets live |
|---|---|
| Your laptop | `.env` (backend) and `frontend/.env.local`, both git-ignored |
| GitHub Actions | No long-lived secrets. Deploys use a short-lived AWS role (OIDC). |
| AWS | AWS Secrets Manager, Mumbai (`ap-south-1`) |

Never paste a secret into a chat, issue, pull request, commit or screenshot. If one leaks, rotate
it first, then clean history.

---

## 0. Secrets hygiene (do this before anything else)

1. **Rotate the old Supabase database password** used by the Streamlit app
   (Supabase → old project → Project Settings → Database → Reset database password). It was
   committed to the public `portfolio_analyzer` repo and must be treated as known to anyone.
2. Put the new connection string in the two places that used the old one:
   - Streamlit Cloud → coniferwealth app → Settings → Secrets → `DATABASE_URL = "..."`
   - GitHub → `portfolio_analyzer` → Settings → Secrets and variables → Actions → `DATABASE_URL`
3. **Delete and re-clone your local `portfolio_analyzer` folder** after its history is rewritten.
   An old clone still holds the password, and pushing from it would put it back on GitHub.
4. In every repo you work in: `pip install pre-commit && pre-commit install`. The gitleaks hook
   then blocks a commit that contains a secret, including database URLs with a password
   (`.gitleaks.toml` adds that rule, because gitleaks' defaults miss it).

---

## 1. Local machine

Needs: Git, Python 3.11+, Node 20+.

```bash
git clone https://github.com/hprithvi/conifer-wealth-service.git conifer-as-a-service
cd conifer-as-a-service
git pull origin main
pip install pre-commit && pre-commit install

# backend
python -m venv .venv && source .venv/bin/activate
pip install -e "backend[dev]"
cp .env.example .env && chmod 600 .env

# frontend
cd frontend && npm install && cp .env.example .env.local && chmod 600 .env.local && cd ..
```

> `main` only has the engine today. The login, demo, CAS parsing and daily-load work is on
> stacked feature branches; merge them in order (frontend-otp-login → demo/phone-preview →
> cas-parsing → daily-load), or merge `feature/daily-load`, which contains all four.

### Variables to fill in

**Backend `.env`** (repo root)

| Variable | Local value | Where it comes from |
|---|---|---|
| `DATABASE_URL` | `sqlite:///conifer-dev.db` to work offline, or the Supabase pooler URL (step 2) | Supabase → Connect |
| `SUPABASE_URL` | `https://<ref>.supabase.co` | Supabase → Project Settings → Data API |
| `SUPABASE_ANON_KEY` | the **publishable** key (`sb_publishable_…`) | Supabase → Project Settings → API Keys |
| `SUPABASE_SERVICE_ROLE_KEY` | leave as `replace-me` locally; nothing reads it yet | the **secret** key (`sb_secret_…`), only when needed |
| `CORS_ORIGINS` | keep the default | — |
| `SMTP_*`, `ALERT_EMAIL_*` | leave empty: alerts are only logged | Amazon SES SMTP credentials (step 3) |
| `POSTHOG_API_KEY` | leave as `replace-me` until analytics is wired up | PostHog → Project settings |

**Frontend `frontend/.env.local`**

| Variable | Value |
|---|---|
| `VITE_SUPABASE_URL` | same as `SUPABASE_URL` |
| `VITE_SUPABASE_ANON_KEY` | the publishable key (safe in the browser by design) |
| `VITE_API_BASE_URL` | `http://localhost:8000` |

Never put the secret key or the database password in any `VITE_` variable: everything prefixed
`VITE_` is bundled into public JavaScript.

### Run

```bash
uvicorn conifer.api.main:app --reload --app-dir backend   # http://localhost:8000/docs
cd frontend && npm run dev                                  # http://localhost:5173
```

---

## 2. Supabase (new project for Conifer)

Use a **new** project for Conifer rather than the old Streamlit one, so the two can be shut
down, rotated and billed separately.

1. supabase.com → New project → name `conifer-prod`, region **South Asia (Mumbai)**. Generate the
   database password with the dashboard's generator and save it straight into your password
   manager.
2. Project Settings → **API Keys**: copy the publishable key and project URL into your local env
   files. Leave the secret key in the dashboard until a server component needs it. (Supabase is
   retiring the legacy `anon`/`service_role` JWT keys in early 2027, so use the new ones.)
3. Project Settings → **JWT Keys**: confirm the current signing key is asymmetric (ECC P-256 or
   RSA). The API verifies logins against the public keys at `/auth/v1/.well-known/jwks.json`, so
   it never stores a shared secret. If it still shows only a legacy HS256 secret, click
   "Migrate JWT secret" and rotate to the new key.
4. **Connect** → choose the **Transaction pooler** (port 6543) connection string for AWS. The
   direct `db.<ref>.supabase.co` address is IPv6-only, and Lambda's outbound traffic is IPv4, so
   the pooler is the address that works from AWS. Use the Session pooler (port 5432) for local
   tools such as `psql`.
5. Authentication settings: follow `docs/auth-setup.md` (code-only email template, 600-second
   expiry, 6 digits, Site URL `https://coniferwealth.in`, redirect `http://localhost:5173`).
6. Authentication → SMTP: fill in after Amazon SES is verified (step 3).

---

## 3. AWS (Mumbai, `ap-south-1`)

### 3a. Account basics (one-time, about 30 minutes)

1. Turn on MFA for the root user, then stop using root. Create an IAM Identity Center user for
   yourself with `AdministratorAccess` and log in with that.
2. Billing → Budgets: create a monthly budget (for example ₹2,000) with email alerts at 50%, 80%
   and 100%.
3. Region selector: **Asia Pacific (Mumbai)** for everything except the CloudFront certificate
   (see 4).

### 3b. Amazon SES (login codes and alert emails)

1. SES → Identities → Create identity → Domain → `coniferwealth.in`, with Easy DKIM (RSA 2048) and
   a custom MAIL FROM domain `mail.coniferwealth.in`.
2. Add the DNS records SES shows (3 DKIM CNAMEs, MX and SPF TXT for the MAIL FROM domain), plus a
   DMARC record: `_dmarc.coniferwealth.in  TXT  "v=DMARC1; p=none; rua=mailto:contact@coniferwealth.in"`.
3. Request **production access** (SES starts in a sandbox that only sends to verified addresses).
   Use case: transactional login codes and internal alerts, opt-in users only, no marketing.
4. SES → SMTP settings → Create SMTP credentials. Paste them into **Supabase → SMTP** (sender
   `login@coniferwealth.in`, host `email-smtp.ap-south-1.amazonaws.com`, port 587), and later
   into Secrets Manager for the alert emails. Nowhere else.

### 3c. Secrets Manager

Create one secret, `conifer/prod`, with these keys:
`DATABASE_URL` (pooler URL), `SUPABASE_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`,
`SMTP_PASSWORD`, `ALERT_EMAIL_FROM`, `ALERT_EMAIL_TO`, `POSTHOG_API_KEY`.

### 3d. GitHub → AWS without stored keys (OIDC)

1. IAM → Identity providers → Add → OpenID Connect, URL `https://token.actions.githubusercontent.com`,
   audience `sts.amazonaws.com`.
2. Create role `conifer-github-deploy` trusted by that provider, limited to
   `repo:hprithvi/conifer-wealth-service:ref:refs/heads/main`. Permissions: push to the ECR
   repo, update the Lambda functions, sync the S3 site bucket, invalidate CloudFront.
3. Add the role ARN to GitHub as a repository **variable** (not a secret: an ARN is not secret)
   named `AWS_DEPLOY_ROLE_ARN`. No AWS access keys are created at all.

---

## 4. Hosting on coniferwealth.in

Recommended shape for the pilot (low, spiky traffic, so pay-per-request beats always-on servers):

| Address | What | AWS service |
|---|---|---|
| `coniferwealth.in`, `www.` | React site | S3 (private) + CloudFront |
| `api.coniferwealth.in` | FastAPI | Lambda (container image) + API Gateway HTTP API |
| — | Daily data load, 23:30 and 07:30 IST | Lambda + EventBridge Scheduler |
| — | Secrets | Secrets Manager |

Think of it like a shop: CloudFront is the shop window that's copied to every street corner
(fast everywhere, costs almost nothing when nobody's looking), and Lambda is staff who are only
paid while serving a customer. If traffic grows to steady daily use, the API moves to ECS Express
Mode (Fargate with a load balancer), which is AWS's recommended successor now that App Runner is
closed to new customers.

Steps once the details below are in:

1. Route 53 → Hosted zone `coniferwealth.in`, then point the registrar's nameservers to it (or
   add records at the registrar if you keep DNS there). Copy existing MX/TXT records first so
   `contact@coniferwealth.in` keeps working.
2. ACM certificates: `coniferwealth.in` + `www.coniferwealth.in` in **us-east-1** (CloudFront only
   reads certificates from there), and `api.coniferwealth.in` in **ap-south-1**. DNS validation.
3. Deploy workflow (to be added): on merge to `main`, build the frontend → S3 → CloudFront
   invalidation; build the backend image → ECR → update Lambda. Both via the OIDC role.
4. API Gateway custom domain `api.coniferwealth.in` → Lambda; Route 53 alias records for all
   three names.
5. Production frontend build gets `VITE_API_BASE_URL=https://api.coniferwealth.in`.

### Details needed to host

- **Registrar** for coniferwealth.in, and whether you're happy moving DNS to Route 53.
- **Existing DNS records**, especially MX/TXT for email on the domain (which mail provider runs
  `contact@coniferwealth.in`?).
- **Canonical address**: `coniferwealth.in` with `www` redirecting to it, or the reverse.
- **AWS account ID** (12 digits; not secret) and confirmation that Mumbai is the region.
- **Supabase project ref** (the `<ref>` in `<ref>.supabase.co`; not secret).
- **Monthly budget ceiling** for alerts.
- **SES production access** approved (AWS emails you, usually within a day).

None of these are secrets. Passwords, keys and connection strings never need to be shared:
you paste them into Supabase, Secrets Manager or your local `.env` yourself.
