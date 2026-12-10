"""Parse NSE's daily all-indices close file (ind_close_all_DDMMYYYY.csv).

Kept: closing level and dividend yield, which the engine uses for its dividend-yield
correction of price indices. Columns are found by header name.
"""

from __future__ import annotations

import io
from datetime import date

import pandas as pd

BENCHMARKS = ("NIFTY 50", "NIFTY 500")  # BSE 500 is not on NSE; NIFTY 500 stands in for it


def parse_index_csv(text: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), dtype=str)
    df.columns = df.columns.str.strip()

    def pick(*needles: str) -> str:
        for c in df.columns:
            if all(n in c.lower() for n in needles):
                return c
        raise ValueError(f"index file has no column like {needles}")

    out = pd.DataFrame(
        {
            "index_name": df[pick("index name")].str.strip().str.upper(),
            "trade_date": pd.to_datetime(
                df[pick("index date")].str.strip(), dayfirst=True, format="mixed"
            ).dt.date,
            "close": pd.to_numeric(df[pick("closing")].str.strip(), errors="coerce"),
            "div_yield": pd.to_numeric(df[pick("div yield")].str.strip().replace("-", None), errors="coerce"),
        }
    )
    return out.dropna(subset=["close"]).reset_index(drop=True)


def file_date(df: pd.DataFrame) -> set[date]:
    return set(df["trade_date"])
