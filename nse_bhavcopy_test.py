#!/usr/bin/env python3
"""Connectivity and schema test for NSE daily F&O UDiFF Bhavcopy.

This is a read-only test. It does not touch Angel One credentials or scanner code.
"""
from __future__ import annotations

import io
import os
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

BASE = "https://nsearchives.nseindia.com/content/fo"
REPORTS = "https://www.nseindia.com/all-reports-derivatives"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}

def main() -> int:
    session = requests.Session()
    session.headers.update(HEADERS)

    print("NSE F&O Bhavcopy connectivity test")
    print("1) Checking NSE reports page...")
    try:
        page = session.get(REPORTS, timeout=(10, 25))
        print(f"   Reports page: HTTP {page.status_code}; bytes={len(page.content)}")
        page.raise_for_status()
    except requests.RequestException as exc:
        print(f"   REPORTS_PAGE_FAILED: {type(exc).__name__}: {exc}")

    # The newest trading-day file may be absent on weekends/holidays.
    # Search back up to 10 calendar days, newest first.
    today = datetime.now(timezone.utc).date()
    candidates = [today - timedelta(days=i) for i in range(10)]
    last_error = None
    for day in candidates:
        stamp = day.strftime("%Y%m%d")
        filename = f"BhavCopy_NSE_FO_0_0_0_{stamp}_F_0000.csv.zip"
        url = f"{BASE}/{filename}"
        print(f"2) Trying {day.isoformat()} : {url}")
        try:
            response = session.get(url, timeout=(10, 40))
            print(f"   HTTP {response.status_code}; bytes={len(response.content)}")
            if response.status_code != 200 or not response.content.startswith(b"PK"):
                last_error = f"HTTP {response.status_code}; not a ZIP file"
                continue
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                csv_names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
                if not csv_names:
                    last_error = "ZIP contains no CSV"
                    continue
                with archive.open(csv_names[0]) as f:
                    df = pd.read_csv(f, low_memory=False)
            break
        except (requests.RequestException, zipfile.BadZipFile, pd.errors.ParserError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            print(f"   Download/parse issue: {last_error}")
            time.sleep(1)
    else:
        print(f"RESULT: NSE_BHAVCOPY_UNAVAILABLE; last_error={last_error}")
        return 1

    print(f"3) CSV loaded: {len(df):,} rows x {len(df.columns)} columns")
    print("   Columns:", ", ".join(map(str, df.columns)))
    required = {"TckrSymb", "FinInstrmTp", "XpryDt", "OpnPric", "HghPric", "LwPric", "ClsPric"}
    missing = sorted(required - set(df.columns))
    if missing:
        print("RESULT: FILE_DOWNLOADED_BUT_SCHEMA_UNRECOGNIZED; missing:", missing)
        return 2

    # NSE UDiFF uses STF (Stock Futures) and IDF (Index Futures).
    # Retain legacy labels too, in case NSE changes the export format.
    instrument_types = df["FinInstrmTp"].astype(str).str.strip().str.upper()
    print("   Instrument type values:", sorted(instrument_types.unique().tolist()))
    fut = df[instrument_types.isin(["STF", "IDF", "FUTSTK", "FUTIDX"])].copy()
    fut_types = fut["FinInstrmTp"].astype(str).str.strip().str.upper()
    stock = fut[fut_types.isin(["STF", "FUTSTK"])].copy()
    print(f"4) Futures rows: {len(fut):,}; Stock Futures: {len(stock):,}")
    print("   Stock Futures symbols:", stock["TckrSymb"].nunique())
    if stock.empty:
        print("RESULT: FILE_DOWNLOADED_BUT_NO_STOCK_FUTURES_FOUND")
        return 3
    print("   Sample:")
    cols = [c for c in ["TckrSymb", "XpryDt", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol", "OpnIntrst"] if c in stock.columns]
    print(stock[cols].head(8).to_string(index=False))

    out = Path("nse_bhavcopy_test_output")
    out.mkdir(exist_ok=True)
    df.to_csv(out / "nse_fo_bhavcopy.csv", index=False)
    stock.to_csv(out / "nse_stock_futures.csv", index=False)
    (out / "test_summary.txt").write_text(
        f"Date file: {day.isoformat()}\nTotal rows: {len(df)}\nFutures rows: {len(fut)}\n"
        f"Stock futures rows: {len(stock)}\nUnique stock futures symbols: {stock['TckrSymb'].nunique()}\n",
        encoding="utf-8",
    )
    print("RESULT: NSE_BHAVCOPY_DOWNLOAD_AND_STOCK_FUTURES_PARSE_SUCCESS")
    print("Saved test CSVs to nse_bhavcopy_test_output/")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
