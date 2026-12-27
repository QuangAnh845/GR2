import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pyspark.sql import SparkSession, functions as F

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]
from analytics.backtest import Config, backtest
from create_tables import create_tables

TABLE = "crypto.backtest_results"


def read_days(spark, as_of=None):
    candles = spark.table("crypto.bitcoin_ohlc_1d").select("open_time", "open", "close")
    signals = (spark.table("crypto.bitcoin_signals").where("interval = '1d'")
               .select("open_time", "signal", "rule_version"))
    joined = candles.join(signals, "open_time", "full")
    if as_of:
        joined = joined.where(F.to_date("open_time") <= as_of)
    rows = (joined
            .where("open_time + INTERVAL 1 DAY <= current_timestamp()")
            .orderBy("open_time").withColumn("date", F.to_date("open_time")).collect())
    versions = {r.rule_version for r in rows}
    if not rows or None in versions or len(versions) != 1:
        raise ValueError("Expected daily candles with one complete signal version. Refresh signals first.")
    return [r.asDict() for r in rows], versions.pop()


def write_json(spark, key, values):
    conf = spark.sparkContext._jsc.hadoopConfiguration()
    endpoint = spark.conf.get("spark.sql.catalog.lakehouse.s3.endpoint")
    conf.set("fs.s3a.endpoint", endpoint)
    conf.set("fs.s3a.path.style.access", "true")
    conf.set("fs.s3a.connection.ssl.enabled", str(endpoint.startswith("https")).lower())
    conf.set("fs.s3a.aws.credentials.provider", "com.amazonaws.auth.EnvironmentVariableCredentialsProvider")
    path = spark._jvm.org.apache.hadoop.fs.Path(f"s3a://serving/{key}")
    payload = json.dumps(values, allow_nan=False).encode()
    stream = path.getFileSystem(conf).create(path, True)
    try:
        stream.write(bytearray(payload))
    finally:
        stream.close()


def run(spark, config, source="crypto.bitcoin_signals", as_of=None):
    bars, version = read_days(spark, as_of)
    if as_of and bars[-1]["date"] != as_of:
        raise ValueError(f"Missing closing candle for weekly backtest on {as_of}")
    results = backtest(bars, config)
    run_id = f"weekly-{as_of}" if as_of else uuid4().hex
    created = datetime.now(timezone.utc)
    records = []
    print(f"run_id={run_id} rule={version} source={source} config={config}")
    for segment, result in results.items():
        for name in ("trades", "equity_curve"):
            write_json(spark, f"backtests/{run_id}/{segment}/{name}.json", result[name])
        metrics = {k: v for k, v in result.items() if k not in ("trades", "equity_curve")}
        print(segment, metrics, flush=True)
        records.append(dict(run_id=run_id, rule_version=version, created_at=created,
                            segment=segment, data_source=source, **asdict(config), **metrics,
                            trades=json.dumps(result["trades"], allow_nan=False)))
    table = "lakehouse." + TABLE
    frame = spark.createDataFrame(records, spark.table(table).schema)
    if as_of:
        from build_ohlc_indicators import merge
        merge(spark, table, frame, F.col("run_id") == run_id,
              ["run_id", "segment"], ignore_changes=("created_at",))
        write_json(spark, f"backtests/{run_id}/summary.json", {
            r["segment"]: {k: str(v) if k in ("period_start", "period_end") else v
                           for k, v in r.items() if k not in ("created_at", "trades")}
            for r in records})
    else:
        frame.writeTo(table).append()
    return run_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fee", type=float, default=Config.fee)
    parser.add_argument("--capital", type=float, default=Config.capital)
    parser.add_argument("--train-fraction", type=float, default=Config.train_fraction)
    parser.add_argument("--delay-days", type=int, default=Config.delay_days)
    args = parser.parse_args()
    config = Config(**vars(args))
    spark = SparkSession.builder.appName("bitcoin-backtest").getOrCreate()
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.session.timeZone", "UTC")
        create_tables(spark)
        run(spark, config)
    finally:
        spark.stop()
