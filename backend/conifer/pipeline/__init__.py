"""Daily market-data load: AMFI NAVs, NSE bhav copy and NSE index closes.

Each source loads on its own, retries, catches up missed days, quarantines bad files instead of
loading them, and records every attempt in a load log. See docs/daily-load.md.
"""
