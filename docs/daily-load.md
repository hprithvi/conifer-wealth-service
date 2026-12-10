# Daily market-data load

Loads three sources every trading day into Postgres (Supabase, Mumbai):

| Source | What | Published | Where |
| --- | --- | --- | --- |
| `amfi_nav` | NAV of every open-ended scheme, stored by ISIN (payout and reinvestment ISINs both) | by 23:00 IST | AMFI NAV history report, one day at a time |
| `nse_bhav` | Close of every NSE stock and ETF (EQ and BE series), stored by symbol | about 18:00 IST | `nsearchives.nseindia.com/products/content/sec_bhavdata_full_DDMMYYYY.csv` |
| `nse_index` | NIFTY 50 and NIFTY 500 close and dividend yield | about 18:00 IST | `nsearchives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv` |

NIFTY 500 stands in for BSE 500, which NSE does not publish.

## Schedule

| Run | Time (IST) | Command |
| --- | --- | --- |
| Evening | 23:30 every day | `python -m conifer.pipeline run` |
| Morning (final) | 07:30 every day | `python -m conifer.pipeline run --final` |

`DATABASE_URL` must point at the database. The scheduler (EventBridge on AWS) is set up with
the deployment.

## What happens when a day fails

1. **Network or server error:** retried three times within the run, two and four minutes apart.
2. **Today's file not out yet:** marked `pending`. No alert, and it doesn't count as a failed run.
3. **Still missing at the next run:** the runner looks back 30 days and loads every trading day
   that isn't `ok`, so a missed Tuesday is loaded by Wednesday's run.
4. **File arrives but looks wrong:** it is **quarantined, not loaded**. The rules:
   - fewer rows than a sane minimum, or under 80% of the last good file
   - another date inside the file
   - more than 5% of rows unreadable
   - duplicate instruments
   - more than 2% of prices moving over 50% in a day

   The file's fingerprint and the reasons go into `quarantine`. A quarantined day is retried on
   later runs, in case the source republishes a corrected file.
5. **Alerts:** the morning run emails every past trading day still not loaded. An evening run
   with no problems sends nothing; a clean morning run sends a one-line "all good" summary.
6. **Giving up:** after 6 scheduled runs (about three days), a day is marked `gave_up`, gets one
   final alert, and is no longer retried automatically. See below.
7. **Users:** analysis keeps working on the last good data. `GET /v1/data/freshness` says how
   current each source is, and anything more than 3 trading days behind is flagged `stale` so
   the app can show a notice. Every report states "prices up to <date>".
8. **Old reports never change:** each run stores its random seed and the history window it used.

Market holidays come from NSE's circulars (`conifer/pipeline/calendar.py`) and are never
fetched. **Add next year's list each December** when NSE publishes it. Without it, every holiday
in that year shows up as a "not published" failure, and the alert text says the holiday list
is missing.

## Responding to an alert

| Alert says | Likely cause | Do this |
| --- | --- | --- |
| `download failed (HTTP 403)` | NSE blocking the request | Check the file opens in a browser; if it does, update the User-Agent in `pipeline/fetch.py` |
| `not published` on a weekday | Unscheduled market closure, or source late | Check the NSE or AMFI site; for a closure, add the date to `calendar.py` |
| `quarantined: ... under 80%` | Partial file from the source | Usually fixed by a later republish; retried automatically |
| `could not read file` | Source changed its format | Compare with the fixture in `tests/fixtures/`, update the parser and its test |
| `gave up after 6 runs` | Any of the above, unresolved | Fix the cause, then reset the day (below) |

To retry a day that has `gave_up`:

```sql
delete from load_log where source = 'nse_bhav' and trade_date = '2026-12-08';
```

Then run `python -m conifer.pipeline run --source nse_bhav`.

## Local run

```bash
cd backend
DATABASE_URL=sqlite:///market.db python -m conifer.pipeline run --source nse_index
DATABASE_URL=sqlite:///market.db python -m conifer.pipeline status
```
