# Security policy

## Reporting a vulnerability

Email contact@coniferwealth.in with "Security" in the subject. Please don't open a public issue.
You'll get a reply within 3 working days.

## How the project handles secrets and data

- **No secrets in the repository.** Configuration comes from environment variables locally
  (`.env`, git-ignored; see `.env.example`) and from AWS Secrets Manager in production.
- **Every commit is scanned.** gitleaks runs as a pre-commit hook and in CI; a detected secret
  fails the build.
- **Dependencies are audited.** Dependabot opens weekly update PRs, `pip-audit --strict` fails
  CI on any known vulnerability, and CodeQL scans the code weekly and on every PR.
- **CAS statements are never stored.** They are parsed in memory; PAN, name, email, phone and
  address are dropped before anything is saved (`backend/conifer/ingest/cas.py`).
- **Analytics records behaviour only.** An allow-list blocks any portfolio or personal data
  (`backend/conifer/analytics.py`), and tests fail if that changes.

If a secret is ever committed: rotate it immediately, then remove it from history. Rotation comes
first, because removing it from history does not un-leak it.
