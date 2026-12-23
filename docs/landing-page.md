# Landing page and cold-email campaigns

The Streamlit app (`harness/app.py`) opens on a public landing page. Visitors can read about Conifer,
open a sample report and request access. Logging in stays invite-only.

## The pictures

The first screen's drawing, `harness/static/landing/falling-together.svg`, is an illustration and shows no
figures. `python harness/scripts/draw_hero.py` draws it again after a change to its sizes. The report picture further down, `report-page.png`, is a saved first page of the sample report, so
opening the page runs no simulation for either. The full sample report is built from the latest prices
when a visitor opens it, so it can differ a little from the picture.

## Email links

Add tags to the app's address:

`https://YOUR-APP.streamlit.app/?for=adviser&c=ria-jan&v=a`

- `for`: `adviser` or `distributor`. Picks the page version; anything else shows the adviser one.
- `c`: the campaign, such as `ria-jan`.
- `v`: the email version, such as `a` or `b`.

`c` and `v` take up to 32 lower-case letters, digits, `-` and `_`. Anything else is dropped. Never put
a recipient's name, email or a personal code in a link: the page says visits are counted by campaign only.

## What is recorded

- **Events**, once per visit: page viewed, sample report opened, request button clicked, request sent.
  Each holds only the tags and the time. A reload is a new visit, and some email scanners count too.
- **Access requests:** email, role, optional note, tags and time. A repeat request keeps the first one.
  Cleared after 12 months, on the next page visit or report run.

The app writes with the public Supabase key, which can only call two checked functions and can't read
either table (`backend/conifer/db/005_interest.sql`). They stop at 5,000 events and 200 requests an hour.

## Reading the results

```bash
python harness/scripts/interest_report.py             # all campaigns, then the list of requests
python harness/scripts/interest_report.py ria-jan     # one campaign
python harness/scripts/invite_testers.py someone@example.org
```

## Deploying on Streamlit Community Cloud

1. Apply the database changes: `python harness/scripts/apply_schema.py`.
2. Create the app from this repository with main file `harness/app.py` and Python 3.12.
3. Add these as top-level secrets: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `PRICES_DATABASE_URL`. **Don't**
   add `SUPABASE_SERVICE_ROLE_KEY` or `DATABASE_URL`: only the scripts use them, from your own computer.
4. Open the page with a test link such as `?c=test&v=a`, send a request and check the report.

Before each send, open the app yourself: it sleeps after a period without visits, and visitors then see
a wake-up button instead of the page.
