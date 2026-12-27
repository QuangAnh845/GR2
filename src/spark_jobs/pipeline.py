"""Airflow Spark entry point for inclusive UTC ranges."""
import argparse
import sys
from pathlib import Path

from pyspark.sql import SparkSession

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).parent), str(ROOT), str(ROOT / "src")]
from src.ingest.pipeline import dates
from analytics.backtest import Config
from analytics.signals import SignalConfig
from build_ohlc_indicators import build as build_ohlc
from build_signals import build as build_signals
from load_raw_to_iceberg import load_day
from run_backtest import run
from export_serving import export_serving, refresh_backtest


def execute(spark, stage, days):
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.conf.set("spark.sql.jsonGenerator.ignoreNullFields", "false")
    if stage == "load_raw_to_iceberg":
        for day in days:
            load_day(spark, day, scheduled=True)
    elif stage == "build_ohlc_indicators":
        build_ohlc(spark, days)
    elif stage == "build_signals":
        build_signals(spark, SignalConfig(), start=days[0])
    elif stage == "export_serving":
        export_serving(spark, days)
    elif stage == "run_backtest":
        run(spark, Config(), as_of=days[-1])
        refresh_backtest(spark)
    else:
        raise ValueError(f"Unknown Spark stage {stage}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage")
    parser.add_argument("start")
    parser.add_argument("end")
    args = parser.parse_args()
    requested = list(dates(args.start, args.end))
    session = SparkSession.builder.appName(args.stage).getOrCreate()
    try:
        session.sparkContext.setLogLevel("WARN")
        execute(session, args.stage, requested)
    finally:
        session.stop()
