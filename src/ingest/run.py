import argparse
import json
import logging
import os
from contextlib import closing
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

import boto3
import numpy as np
import pandas as pd
from botocore.config import Config
from dotenv import dotenv_values

from .binance import fetch_day
from .coingecko_check import check_close

ROOT = Path(__file__).resolve().parents[2]


def storage():
    env = {**dotenv_values(ROOT / ".env.example"), **dotenv_values(ROOT / ".env"),
           **os.environ}
    endpoint = env.get("MINIO_ENDPOINT")
    if not endpoint and env.get("SPARK_CONF_DIR"):
        defaults = Path(env["SPARK_CONF_DIR"]) / "spark-defaults.conf"
        for line in defaults.read_text().splitlines():
            if line.strip().startswith("spark.sql.catalog.lakehouse.s3.endpoint "):
                endpoint = line.split()[1]
                break
    endpoint = endpoint or f"http://localhost:{env['MINIO_API_PORT']}"
    return boto3.client("s3", endpoint_url=endpoint, region_name="us-east-1",
                        aws_access_key_id=env.get("MINIO_ROOT_USER") or env["AWS_ACCESS_KEY_ID"],
                        aws_secret_access_key=env.get("MINIO_ROOT_PASSWORD") or env["AWS_SECRET_ACCESS_KEY"],
                        config=Config(s3={"addressing_style": "path"}))


def validate_day(frame, day):
    expected = pd.date_range(day, periods=1440, freq="min", tz="UTC")
    actual = pd.DatetimeIndex(frame.open_time)
    missing = expected.difference(actual)
    prices = frame[["open", "high", "low", "close"]]
    volumes = frame[["volume", "quote_volume"]]
    checks = {
        "wrong row count": len(frame) != len(expected),
        "duplicate open_time": actual.has_duplicates,
        "missing minutes": len(missing) > 0,
        "unexpected open_time": not actual.isin(expected).all(),
        "invalid prices": not (np.isfinite(prices) & (prices > 0)).all().all(),
        "high below low": (frame.high < frame.low).any(),
        "invalid volume": not (np.isfinite(volumes) & (volumes >= 0)).all().all(),
    }
    errors = [name for name, failed in checks.items() if failed]
    return dict(date=str(day), valid=not errors, rows=len(frame), errors=errors,
                missing_minutes=[minute.isoformat() for minute in missing])


def same_candles(client, key, payload):
    """Preserve the original ingestion timestamp on identical Airflow retries."""
    from pyarrow import ArrowInvalid

    try:
        with closing(client.get_object(Bucket="raw", Key=key)["Body"]) as obj:
            previous = pd.read_parquet(BytesIO(obj.read()))
    except (client.exceptions.NoSuchKey, ArrowInvalid, OSError):
        return False
    current = pd.read_parquet(BytesIO(payload))
    return ("ingested_at" in previous and previous.ingested_at.notna().all()
            and previous.drop(columns="ingested_at").equals(current.drop(columns="ingested_at")))


def ingest_day(day, client, cross_check=False, preserve_unchanged=False):
    frame = fetch_day(day)
    report = validate_day(frame, day)
    prefix = f"binance/BTCUSDT/1m/date={day}/"
    report_key = prefix + "_validation.json"
    if report["valid"]:
        key = prefix + "part-0.parquet"
        payload = frame.to_parquet(engine="pyarrow", index=False, coerce_timestamps="us")
        if not preserve_unchanged or not same_candles(client, key, payload):
            client.put_object(Bucket="raw", Key=key, Body=payload,
                              ContentType="application/vnd.apache.parquet")
    client.put_object(Bucket="raw", Key=report_key,
                      Body=json.dumps(report).encode(), ContentType="application/json")
    if not report["valid"]:
        raise ValueError(f"{day}: {', '.join(report['errors'])}. See s3://raw/{report_key}")
    print(f"{day} rows={len(frame)} validation=passed s3://raw/{prefix}part-0.parquet")
    if cross_check:
        check_close(day, frame.loc[frame.open_time.idxmax(), "close"])
    return report


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--date", type=date.fromisoformat)
    mode.add_argument("--backfill-from", type=date.fromisoformat)
    parser.add_argument("--to", type=date.fromisoformat)
    parser.add_argument("--coingecko", action="store_true")
    args = parser.parse_args()
    if bool(args.backfill_from) != bool(args.to):
        parser.error("--backfill-from and --to must be used together")
    first, last = args.date or args.backfill_from, args.date or args.to
    if first > last:
        parser.error("--to must be on or after --backfill-from")
    logging.basicConfig(level=logging.INFO)
    with closing(storage()) as client:
        for offset in range((last - first).days + 1):
            ingest_day(first + timedelta(days=offset), client, args.coingecko)


if __name__ == "__main__":
    main()
