"""Parse NSE full bhav copy CSVs (sec_bhavdata_full_DDMMYYYY.csv).

The file pads both column names and values with spaces (" SERIES", " EQ"), which broke the
original pipeline with "Missing required columns". Everything is stripped before use.
"""

from __future__ import annotations

import io

import pandas as pd

COLUMNS = {
    "SYMBOL": "symbol",
    "SERIES": "series",
    "DATE1": "date",
    "OPEN_PRICE": "open_price",
    "HIGH_PRICE": "high_price",
    "LOW_PRICE": "low_price",
    "CLOSE_PRICE": "close_price",
    "TTL_TRD_QNTY": "volume",
    "TURNOVER_LACS": "turnover_lacs",
    "NO_OF_TRADES": "trades",
}
NUMERIC = ["open_price", "high_price", "low_price", "close_price", "volume", "turnover_lacs", "trades"]
# EQ: regular equity. BE: trade-for-trade. ETFs on NSE trade in the EQ series.
DEFAULT_SERIES = ("EQ", "BE")


def parse_bhav_csv(text: str, series: tuple[str, ...] = DEFAULT_SERIES) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), dtype=str)
    df.columns = df.columns.str.strip()
    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"bhav copy is missing columns: {missing}")
    df = df[list(COLUMNS)].rename(columns=COLUMNS)
    for col in df.columns:
        df[col] = df[col].str.strip()
    df["date"] = pd.to_datetime(df["date"], format="%d-%b-%Y")
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col].replace("-", None), errors="coerce")
    df = df[df["series"].isin(series)].dropna(subset=["close_price"])
    return df.reset_index(drop=True)
