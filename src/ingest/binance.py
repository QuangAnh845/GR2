import time

import pandas as pd
import requests

URL = "https://data-api.binance.vision/api/v3/klines"
MAX_PAGES = 10
ATTEMPTS = 5
FIELDS = ["open_time", "open", "high", "low", "close", "volume",
          "close_time", "quote_volume", "trade_count"]


def _page(start, end):
    params = dict(symbol="BTCUSDT", interval="1m", startTime=start,
                  endTime=end, limit=1000)
    for attempt in range(ATTEMPTS):
        delay = 2 ** attempt
        try:
            response = requests.get(URL, params=params, timeout=(5, 20))
            if response.status_code in (418, 429) or response.status_code >= 500:
                if attempt == ATTEMPTS - 1:
                    response.raise_for_status()
                retry = response.headers.get("Retry-After", "").strip()
                if retry.isdecimal():
                    delay = max(delay, int(retry))
            else:
                response.raise_for_status()
                page = response.json()
                if not isinstance(page, list):
                    raise ValueError("Expected a Binance kline array")
                return page
        except (requests.Timeout, requests.ConnectionError):
            if attempt == ATTEMPTS - 1:
                raise
        time.sleep(delay)


def fetch_day(date_utc) -> pd.DataFrame:
    """Fetch one UTC calendar day without filling or discarding minutes."""
    start = pd.to_datetime(date_utc, utc=True).normalize()
    cursor = start.value // 1_000_000
    end = cursor + 86_400_000 - 1
    rows = []
    for _ in range(MAX_PAGES):
        page = _page(cursor, end)
        if not page:
            break
        rows.extend(row[:9] for row in page)
        next_cursor = page[-1][0] + 60_000
        if next_cursor > end or next_cursor <= cursor:
            break
        cursor = next_cursor
    else:
        raise RuntimeError(f"{date_utc}: exceeded {MAX_PAGES} Binance pages")

    frame = pd.DataFrame(rows, columns=FIELDS)
    for field in ("open_time", "close_time"):
        frame[field] = pd.to_datetime(frame[field], unit="ms", utc=True)
    for field in ("open", "high", "low", "close", "volume", "quote_volume"):
        frame[field] = pd.to_numeric(frame[field], errors="coerce").astype("float64")
    frame["trade_count"] = pd.to_numeric(frame.trade_count, errors="coerce")
    frame["source"] = "binance"
    frame["ingested_at"] = pd.Timestamp.now(tz="UTC").floor("us")
    return frame
