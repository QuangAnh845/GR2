import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_ohlc_indicators import merge
from create_tables import create_tables
from analytics.signals import SignalConfig, signals

TABLE = "crypto.bitcoin_signals"


def build(spark, config, start=None):
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    create_tables(spark)
    periods = ["1d", "1h"] if config.include_hourly else ["1d"]
    output = []
    for period in periods:
        duration = "1 DAY" if period == "1d" else "1 HOUR"
        rows = (spark.table("crypto.bitcoin_indicators")
                .where(F.col("interval") == period)
                .where(f"open_time + INTERVAL {duration} <= current_timestamp()")
                .join(spark.table(f"crypto.bitcoin_ohlc_{period}").select("open_time", "volume"),
                      "open_time")
                .withColumn("epoch", F.unix_seconds("open_time"))
                .orderBy("open_time").collect())
        for row, decision in zip(rows, signals((r.asDict() for r in rows), config)):
            stamp = datetime.fromtimestamp(row.epoch, timezone.utc)
            if start is None or stamp.date() >= start:
                output.append(dict(open_time=stamp, interval=period, **decision))

    schema = spark.table(TABLE).drop("created_at").schema
    frame = spark.createDataFrame(output, schema).withColumn("created_at", F.current_timestamp())
    scope = F.col("interval").isin(periods)
    if start is not None:
        scope = scope & (F.to_date("open_time") >= start)
    merge(spark, TABLE, frame, scope,
          ["interval", "open_time"], ignore_changes=("created_at",))


def show(spark, period, count):
    rows = (spark.table(TABLE).where(F.col("interval") == period)
            .orderBy(F.desc("open_time")).limit(count)
            .withColumn("utc", F.col("open_time").cast("string")).collect())
    if not rows:
        print(f"No {period} signals available.")
    for row in rows:
        print(f"{row.utc} UTC {period} {row.signal} score={row.score:+d} "
              f"{row.agree_count}/{row.total_rules} indicators agree ({row.rule_version})")
        for reason in row.reasons:
            print(f"  {reason}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--threshold", type=int, choices=range(1, 6),
                        default=SignalConfig.threshold)
    parser.add_argument("--include-hourly", action="store_true")
    parser.add_argument("--latest", type=int, nargs="?", const=1, default=1,
                        help="Number of stored signals to print per selected interval")
    parser.add_argument("--show-only", action="store_true", help="Skip the build")
    args = parser.parse_args()
    if args.latest < 1:
        parser.error("--latest must be positive")
    spark = SparkSession.builder.appName("bitcoin-signals").getOrCreate()
    try:
        spark.sparkContext.setLogLevel("WARN")
        spark.conf.set("spark.sql.session.timeZone", "UTC")
        if not args.show_only:
            build(spark, SignalConfig(args.threshold, args.include_hourly))
        show(spark, "1d", args.latest)
        if args.include_hourly:
            show(spark, "1h", args.latest)
    finally:
        spark.stop()
