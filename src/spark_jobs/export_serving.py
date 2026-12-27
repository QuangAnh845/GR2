"""Export validated chart data, daily report inputs and standalone HTML."""
import argparse
import json
import sys
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import boto3
from botocore.config import Config
from pyspark.sql import SparkSession

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.reports.contract import get, put, validate, validator


def storage(spark):
    return boto3.client("s3", endpoint_url=spark.conf.get("spark.sql.catalog.lakehouse.s3.endpoint"),
                        region_name=spark.conf.get("spark.sql.catalog.lakehouse.client.region"),
                        config=Config(s3={"addressing_style": "path"}))


def query(spark, sql):
    return [json.loads(row) for row in spark.sql(sql).toJSON().collect()]


def candles(spark, interval, limit):
    width = "1 HOUR" if interval == "1h" else "1 DAY"
    rows = query(spark, f"""
        SELECT struct(c.*) AS candle, struct(i.*) AS indicators, struct(l.*) AS levels
        FROM crypto.bitcoin_ohlc_{interval} c
        JOIN crypto.bitcoin_indicators i ON i.open_time=c.open_time AND i.interval='{interval}'
        JOIN crypto.bitcoin_levels l ON l.open_time=c.open_time AND l.interval='{interval}'
        WHERE c.open_time + INTERVAL {width} <= current_timestamp()
        ORDER BY c.open_time DESC LIMIT {limit}
    """)
    return rows[::-1]


def public_candle(row):
    fields = {k: v for k, v in row["indicators"].items() if k not in ("interval", "open_time", "close")}
    return dict(**row["candle"], indicators=fields)


def backtests(spark, through):
    return query(spark, f"""
        SELECT run_id, rule_version, period_start, period_end, days, trade_count,
               win_rate, total_return, annualized_return, max_drawdown, average_trade_return,
               profit_factor, buy_hold_return, final_equity, capital, fee, delay_days, note, data_source
        FROM crypto.backtest_results
        WHERE segment='all' AND period_end <= DATE '{through}'
        ORDER BY period_end DESC, created_at DESC, run_id DESC
    """)


def backtest_file(client, run):
    if not run:
        return None
    prefix = f"backtests/{run['run_id']}/all/"
    return dict(run_id=run["run_id"], rule_version=run["rule_version"],
                metrics={k: v for k, v in run.items() if k not in ("run_id", "rule_version")},
                equity_curve=get(client, prefix + "equity_curve.json"),
                trades=get(client, prefix + "trades.json"))


def refresh_backtest(spark):
    """The Sunday backtest runs after export, so refresh the same public object."""
    with closing(storage(spark)) as client:
        through = date.fromisoformat(get(client, "latest_summary.json")["as_of"])
        runs = backtests(spark, through)
        files = {name: get(client, name) for name in validator().schema["properties"]
                 if name != "backtest_latest.json"}
        files["backtest_latest.json"] = backtest_file(client, runs[0] if runs else None)
        validate(files)
        put(client, "backtest_latest.json", files["backtest_latest.json"])


def snapshot(day, daily, hours, decisions, runs):
    key = day.isoformat()
    bar = daily[key]
    history = [r for r in hours if r["candle"]["open_time"][:10] <= key][-72:]
    levels = bar["levels"]
    if not (levels["support"] or levels["resistance"]) and history:
        if history[-1]["candle"]["open_time"][:10] == key:
            levels = history[-1]["levels"]
    previous = daily.get(str(day - timedelta(days=1)))
    close = bar["candle"]["close"]
    change = (close / previous["candle"]["close"] - 1) * 100 if previous else None
    summary = dict(as_of=key, last_price=close, change_24h_pct=change,
                   trend=bar["indicators"]["trend"], signal=decisions[key], levels=levels)
    return dict(**bar, day=key, decision=decisions[key], summary=summary,
                hourly=[public_candle(r) for r in history],
                backtest=next((r for r in runs if r["period_end"] <= key), None))


def export_serving(spark, days=(), limit=200, render=False):
    if limit < 1:
        raise ValueError("limit must be positive")
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.conf.set("spark.sql.jsonGenerator.ignoreNullFields", "false")
    latest = spark.sql("""
        SELECT max(to_date(open_time)) FROM crypto.bitcoin_ohlc_1d
        WHERE open_time + INTERVAL 1 DAY <= current_timestamp()
    """).first()[0]
    if not latest:
        raise ValueError("No complete daily candles")
    requested = sorted(set(days) | {latest})
    span = (latest - requested[0]).days
    daily_rows = candles(spark, "1d", max(limit, span + 2))
    hours = candles(spark, "1h", max(limit, span * 24 + 72))
    signals = query(spark, f"""
        SELECT * FROM crypto.bitcoin_signals WHERE interval='1d'
        AND to_date(open_time) <= DATE '{latest}'
        ORDER BY open_time DESC LIMIT {max(limit, span + 1)}
    """)[::-1]
    daily = {r["candle"]["open_time"][:10]: r for r in daily_rows}
    decisions = {r["open_time"][:10]: r for r in signals}
    if len(daily) != len(daily_rows) or len(decisions) != len(signals):
        raise ValueError("Duplicate daily candles or signals")
    for day in requested:
        if str(day) not in daily or str(day) not in decisions:
            raise ValueError(f"Missing daily analytics or signal for {day}")
    runs = backtests(spark, latest)
    current = snapshot(latest, daily, hours, decisions, runs)
    with closing(storage(spark)) as client:
        files = {"latest_summary.json": current["summary"],
                 "candles_1h.json": [public_candle(r) for r in hours[-limit:]],
                 "candles_1d.json": [public_candle(r) for r in daily_rows[-limit:]],
                 "signals.json": signals[-limit:],
                 "backtest_latest.json": backtest_file(client, current["backtest"])}
        validate(files)
        for name, value in files.items():
            put(client, name, value)
            print(f"Validated and wrote s3://serving/{name}")
        for day in requested:
            data = current if day == latest else snapshot(day, daily, hours, decisions, runs)
            put(client, f"daily/{day}.json", data)
            if render:
                from src.reports.daily import publish
                publish(client, data, latest=day == latest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--date", type=date.fromisoformat, action="append", default=[])
    args = parser.parse_args()
    spark = SparkSession.builder.appName("export-serving").getOrCreate()
    try:
        spark.sparkContext.setLogLevel("WARN")
        export_serving(spark, args.date, args.limit, render=True)
    finally:
        spark.stop()
