"""Demo history covers the past 365 days. Compare with next midnight UTC.
https://docs.coingecko.com/demo/reference/coins-id-history
"""
import logging
import os
from datetime import datetime, timedelta, timezone

import requests


def check_close(day, close):
    snapshot = day + timedelta(days=1)
    age = (datetime.now(timezone.utc).date() - snapshot).days
    key = os.getenv("COINGECKO_DEMO_API_KEY")
    if not key or not 0 <= age < 365:
        logging.warning("%s: CoinGecko skipped (missing Demo key or outside history)", day)
        return
    try:
        response = requests.get(
            "https://api.coingecko.com/api/v3/coins/bitcoin/history",
            params={"date": snapshot.strftime("%d-%m-%Y"), "localization": "false"},
            headers={"x-cg-demo-api-key": key}, timeout=(5, 15))
        response.raise_for_status()
        usd = float(response.json()["market_data"]["current_price"]["usd"])
        if usd <= 0:
            raise ValueError("invalid CoinGecko price")
        logging.info("%s Binance USDT vs CoinGecko USD: %+.4f%%", day, (close / usd - 1) * 100)
    except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
        logging.warning("%s: CoinGecko check unavailable: %s", day, exc)
