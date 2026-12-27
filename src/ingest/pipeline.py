"""Storage operations shared by the daily and historical Airflow workflows."""
import json
import logging
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from io import BytesIO

import pandas as pd

from .run import ingest_day, storage, validate_day


def dates(start, end):
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first > last or last >= datetime.now(timezone.utc).date():
        raise ValueError(f"Expected closed UTC days with start <= end, got {start}..{end}")
    for offset in range((last - first).days + 1):
        yield first + timedelta(days=offset)


def read_object(client, bucket, key):
    with closing(client.get_object(Bucket=bucket, Key=key)["Body"]) as body:
        return body.read()


def fetch(start, end):
    with closing(storage()) as client:
        for day in dates(start, end):
            ingest_day(day, client, preserve_unchanged=True)


def validate(start, end):
    with closing(storage()) as client:
        for day in dates(start, end):
            prefix = f"binance/BTCUSDT/1m/date={day}/"
            key = prefix + "part-0.parquet"
            payload = read_object(client, "raw", key)
            try:
                frame = pd.read_parquet(BytesIO(payload))
                report = validate_day(frame, day)
            except Exception as exc:
                raise ValueError(f"Cannot validate s3://raw/{key}: {exc}") from exc
            client.put_object(Bucket="raw", Key=prefix + "_validation.json",
                              Body=json.dumps(report).encode(), ContentType="application/json")
            if not report["valid"]:
                raise ValueError(f"Raw validation failed for {day}: {report}")
            logging.info("Validated s3://raw/%s: %d rows", key, report["rows"])


def report(start, end, weekly=False):
    from src.reports.daily import publish
    from src.reports.contract import get

    with closing(storage()) as client:
        latest = get(client, "latest_summary.json")["as_of"]
        for day in dates(start, end):
            data = json.loads(read_object(client, "serving", f"daily/{day}.json"))
            summary = dict(date=str(day), close=data["candle"]["close"],
                           signal=data["decision"]["signal"], score=data["decision"]["score"],
                           reasons=data["decision"]["reasons"], trend=data["indicators"]["trend"])
            if weekly:
                summary["backtest"] = json.loads(read_object(
                    client, "serving", f"backtests/weekly-{day}/summary.json"))
                data["backtest"] = summary["backtest"]["all"]
            publish(client, data, latest=str(day) == latest)
            key = f"reports/{day}.json"
            client.put_object(Bucket="serving", Key=key, ContentType="application/json",
                              Body=json.dumps(summary, ensure_ascii=False).encode())
            logging.info("Report s3://serving/%s signal=%s", key, summary["signal"])
