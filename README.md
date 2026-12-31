# Conifer Wealth Service

Conifer analyses an Indian investment portfolio (mutual funds, ETFs and stocks) and shows how
diversified it is and what range of returns it might deliver. Investors upload their
Consolidated Account Statement (CAS) or enter holdings by hand, then compare their current
portfolio with a model portfolio side by side.

It serves three audiences from one engine:

- **Investors**, self-serve on coniferwealth.in
- **Fee-only advisers** (SEBI-registered), on a fixed monthly plan
- **Distributors and distributor platforms**, white-labelled and paid per run

Conifer provides analysis only, never investment advice.

## What the engine computes

| Output | Method |
| --- | --- |
| Diversification scores (0-100, higher is better) | **Spread** = 100 × (1 − sum of squared weights); **Independence** = 100 × (1 − position-weighted average correlation); **Offset** = 100 × (1 − portfolio volatility ÷ weighted average volatility of holdings) |
| Range of returns, 1 month to 5 years | Monte Carlo by block bootstrap of real historical days; reports the 10th, 50th and 90th percentiles |
| Reproducibility | Every run stores its random seed and data window, so any report can be replayed exactly |
| Projected Sharpe ratio | Simulated median return, annualised, against a stated risk-free rate |
| Risk comparison of two portfolios | Rule-based verdict ("more", "less" or "about equally risky") with fixed wording; no generative AI |
| Data quality | Every price series is checked for gaps, duplicates, stale prices, extreme moves and short history before use |
| CAS upload | CAMS, KFintech, NSDL and CDSL statements read in memory with casparser; only holdings are kept, never PAN, contact details, folios or transactions. Bonds and NPS are listed as left out |
| Daily data load | AMFI NAVs, NSE bhav copy and NIFTY 50/500 loaded twice nightly with retries, automatic catch-up of missed days, quarantine of suspicious files and email alerts. See [docs/daily-load.md](docs/daily-load.md) |
| Name matching | Fuzzy matching of fund and stock names to ISINs; plan (Direct/Regular) and option (Growth/IDCW) must agree, and uncertain matches go to the user to confirm |

## Repository layout

```
backend/
  conifer/
    engine/      simulation, diversification, metrics, comparison, data quality
    resolver/    fuzzy matching of names to ISINs
    ingest/      CAS parsing in memory (personal details dropped)
    data/        mfapi.in NAV history, NSE bhav copy parsing
    analytics.py behaviour-only event allow-list
    api/         FastAPI app
    db/          Postgres schema with row-level security
  tests/
    unit/        one module at a time
    functional/  end-to-end through the API
    golden/      locked expected outputs; any change in results fails
frontend/        React + TypeScript app (Vite): home page, email-OTP login, consent, dashboard
harness/         Streamlit app: public landing page, then one investor's portfolio behind login
  conifer_harness/investor/  logged-in pages: my portfolio, statement upload, report, comparison with
                             a model, model library
  conifer_harness/issues.py  "What to look at first": closely moving pairs, what held returns back
  content/                   the methods, data and storage page
docs/            setup guides (auth-setup.md: Supabase email OTP; landing-page.md: campaign links and results)
```

## Running it locally

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp ../.env.example ../.env   # fill in real values; never commit .env
pytest                       # unit, functional and golden tests
uvicorn conifer.api.main:app --reload
```

Frontend, in a second terminal:

```bash
cd frontend
npm install
cp .env.example .env.local   # Supabase URL and anon key (both public by design)
npm run dev                  # http://localhost:5173
npm test
```

Login needs a Supabase project configured as described in `docs/auth-setup.md`.

### Running in Docker

Needs Docker Desktop (or Docker Engine) running.

```bash
cp .env.example .env         # fill in real values; never commit .env
docker compose up --build    # API on http://localhost:8000, Streamlit harness on http://localhost:8501
curl localhost:8000/health   # {"status":"ok",...}
docker compose down          # stop
```

The images run as a non-root user and read their configuration from `.env`, so no secrets are
baked in; the `.dockerignore` files keep `.env`, tests and virtualenvs out of the builds. The
harness also needs `PRICES_DATABASE_URL` set. The React app in `frontend/` is not containerised.

## Quality and security rules

- **No secrets in the repo.** Configuration comes from environment variables (see
  `.env.example`) and AWS Secrets Manager in production. gitleaks blocks secrets in a pre-commit
  hook and in CI.
- **Tests designed to fail on change.** Unit and functional tests cover every module. Golden
  tests lock exact outputs for fixed seeds, so any change in results fails CI until
  `tests/golden/expected.json` is regenerated on purpose (`python -m tests.golden.regenerate`)
  and explained in the pull request.
- **Regression on every change.** CI runs the full suite, including golden tests, on every push
  and pull request. Coverage must stay above 90%.
- **Vulnerability management.** Dependabot opens weekly update PRs; `pip-audit --strict` and
  `npm audit` fail CI on any known vulnerability; CodeQL scans Python and TypeScript weekly and on
  every PR.
- **Credible open-source libraries only:** FastAPI, pandas, NumPy, rapidfuzz, httpx, casparser,
  PyJWT; React, React Router, Supabase JS, Vite, Vitest, Testing Library.
- **Privacy by design.** CAS PDFs are never stored, analytics records behaviour only, and every
  database table is restricted to its owner by row-level security. See `SECURITY.md`.

## Data sources

- Instrument master: the ISIN database bundled with [casparser-isin](https://github.com/codereverser/casparser-isin) (MIT): fund names, SEBI categories, stock issuers and NSE symbols. Updated when Dependabot bumps the package.

- Mutual fund NAVs: [mfapi.in](https://www.mfapi.in/)
- Stocks and ETFs: NSE bhav copies
- Benchmarks: NIFTY 50 and BSE 500 price indices with a dividend-yield correction, labelled as
  such in reports (total-return indices to follow if licensed)

## Licence

MIT. See `LICENSE`.
