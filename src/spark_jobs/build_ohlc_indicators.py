import argparse
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]
from create_tables import create_tables
from analytics.indicators import indicators
from analytics.levels import levels


def aggregate(minutes, size, cutoff):
    window = F.window("open_time", f"{size} minutes")
    return (minutes.groupBy(window)
            .agg(F.min_by("open", "open_time").alias("open"),
                 F.max("high").alias("high"), F.min("low").alias("low"),
                 F.max_by("close", "open_time").alias("close"),
                 F.sum("volume").alias("volume"), F.count("*").alias("n"),
                 F.countDistinct(F.when(
                     F.col("open_time") == F.date_trunc("minute", "open_time"),
                     F.col("open_time"))).alias("distinct_minutes"))
            .where((F.col("window.end") <= cutoff) & (F.col("n") == size)
                   & (F.col("distinct_minutes") == size))
            .selectExpr("window.start AS open_time", "open", "high", "low", "close", "volume"))


def merge(spark, table, frame, scope, keys, ignore_changes=()):
    # Remove stale windows too, for example when a previously loaded minute disappears.
    current = spark.table(table).where(scope)
    frame = frame.cache()
    try:
        count = frame.count()
        stale = current.join(frame.select(*keys), keys, "left_anti")
        changes = frame.withColumn("_remove", F.lit(False)).unionByName(
            stale.withColumn("_remove", F.lit(True)))
        changes.createOrReplaceTempView("candle_changes")
        match = " AND ".join(f"t.`{k}` = s.`{k}`" for k in keys)
        cols = [f"`{c}`" for c in frame.columns]
        equal = " AND ".join(f"t.`{c}` <=> s.`{c}`" for c in frame.columns
                             if c not in ignore_changes)
        updates = ", ".join(f"{c} = s.{c}" for c in cols)
        values = ", ".join(f"s.{c}" for c in cols)
        spark.sql(f"""
            MERGE INTO {table} t USING candle_changes s ON {match}
            WHEN MATCHED AND s._remove THEN DELETE
            WHEN MATCHED AND NOT ({equal}) THEN UPDATE SET {updates}
            WHEN NOT MATCHED AND NOT s._remove THEN INSERT ({', '.join(cols)}) VALUES ({values})
        """)
        print(f"{table}: {count} complete rows in scope", flush=True)
    finally:
        frame.unpersist()


def build(spark, days=(), swing_window=3, tolerance=0.005, limit=3):
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    create_tables(spark)
    cutoff = datetime.now(timezone.utc)
    scope = F.to_date("open_time").isin(list(days)) if days else F.lit(True)
    minutes = spark.table("crypto.bitcoin").where(scope).cache()
    try:
        for period, size in (("5m", 5), ("1h", 60), ("1d", 1440)):
            merge(spark, "crypto.bitcoin_ohlc_" + period,
                  aggregate(minutes, size, cutoff), scope, ["open_time"])
    finally:
        minutes.unpersist()

    # Replay the ordered prefix to recover exact recursive state, then write the suffix.
    start = min(days) if days else date.min
    metrics, pivots = [], []
    for period in ("1h", "1d"):
        bars = (spark.table("crypto.bitcoin_ohlc_" + period)
                .selectExpr("unix_seconds(open_time) AS epoch", "close", "high", "low", "volume")
                .orderBy("epoch").collect())
        for bar, values, points in zip(bars, indicators(bars),
                                       levels(bars, swing_window, tolerance, limit)):
            stamp = datetime.fromtimestamp(bar.epoch, timezone.utc)
            if stamp.date() >= start:
                metrics.append(dict(interval=period, open_time=stamp, **values))
                pivots.append(dict(interval=period, open_time=stamp, **points))

    suffix = F.to_date("open_time") >= start if days else F.lit(True)
    for table, rows in (("crypto.bitcoin_indicators", metrics), ("crypto.bitcoin_levels", pivots)):
        frame = spark.createDataFrame(rows, schema=spark.table(table).schema)
        merge(spark, table, frame, suffix, ["interval", "open_time"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", type=date.fromisoformat, action="append", default=[])
    parser.add_argument("--swing-window", type=int, default=3)
    parser.add_argument("--tolerance", type=float, default=0.005)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    session = SparkSession.builder.appName("bitcoin-analytics").getOrCreate()
    try:
        session.sparkContext.setLogLevel("WARN")
        build(session, args.date, args.swing_window, args.tolerance, args.limit)
    finally:
        session.stop()
