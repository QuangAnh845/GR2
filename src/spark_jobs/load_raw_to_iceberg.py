import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from create_tables import create_tables


def audit(spark, day, scheduled=False):
    table = spark.table("crypto.bitcoin")
    daily = table.where(F.col("open_time").cast("date") == day)
    stats = daily.agg(
        F.count("*").alias("rows"),
        F.min("open_time").cast("string").alias("first"),
        F.max("open_time").cast("string").alias("last"),
    ).first()
    expected = spark.sql(f"""
        SELECT explode(sequence(TIMESTAMP '{day} 00:00:00',
               TIMESTAMP '{day} 23:59:00', INTERVAL 1 MINUTE)) AS open_time
    """)
    gaps = [row.minute for row in expected.join(daily, "open_time", "left_anti")
            .orderBy("open_time").selectExpr("CAST(open_time AS STRING) AS minute").collect()]
    duplicate = table.groupBy("open_time").count().where("count > 1").first()
    valid = (stats.rows == 1440 and not gaps and duplicate is None
             and stats.first == f"{day} 00:00:00" and stats.last == f"{day} 23:59:00")
    status = "PASS" if valid else "FAIL"
    # Standalone runs retain their audit trail. A retry of the same daily
    # result should not create another identical audit record.
    guard = f"""WHERE NOT EXISTS (
        SELECT 1 FROM (SELECT status, `rows` FROM crypto.pipeline_audit
            WHERE `date` = DATE '{day}' ORDER BY checked_at DESC LIMIT 1) last_check
        WHERE last_check.status = '{status}' AND last_check.`rows` = {stats.rows}
    )""" if scheduled else ""
    spark.sql(f"""
        INSERT INTO crypto.pipeline_audit
        SELECT DATE '{day}', CAST({stats.rows} AS BIGINT), '{status}', current_timestamp()
        {guard}
    """)
    print(f"date={day} rows={stats.rows} status={status} min={stats.first} "
          f"max={stats.last} gaps={gaps} duplicate={duplicate}", flush=True)
    if not valid:
        raise ValueError(f"{day}: {stats.rows} rows, missing minutes={gaps}, duplicate={duplicate}")
    return stats.rows


def load_day(spark, day, root="s3a://raw/binance/BTCUSDT/1m", scheduled=False):
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    create_tables(spark)
    if root.startswith("s3a://"):
        hadoop = spark.sparkContext._jsc.hadoopConfiguration()
        endpoint = spark.conf.get("spark.sql.catalog.lakehouse.s3.endpoint")
        hadoop.set("fs.s3a.endpoint", endpoint)
        hadoop.set("fs.s3a.path.style.access", "true")
        hadoop.set("fs.s3a.connection.ssl.enabled", str(endpoint.startswith("https")).lower())
        hadoop.set("fs.s3a.aws.credentials.provider",
                   "com.amazonaws.auth.EnvironmentVariableCredentialsProvider")

    columns = spark.table("crypto.bitcoin").columns
    raw = spark.read.parquet(f"{root}/date={day}/").select(*columns)
    if raw.where("open_time IS NULL").first() or raw.where(
            F.col("open_time").cast("date") != day).first():
        raise ValueError(f"{day}: null or out-of-day open_time in raw partition")
    if raw.groupBy("open_time").count().where("count > 1").first():
        raise ValueError(f"{day}: duplicate raw open_time")
    raw.createOrReplaceTempView("raw_minutes")
    spark.sql(f"""
        MERGE INTO crypto.bitcoin AS target USING raw_minutes AS incoming
        ON target.open_time = incoming.open_time
           AND target.open_time >= TIMESTAMP '{day}'
           AND target.open_time < TIMESTAMP '{day + timedelta(days=1)}'
        WHEN MATCHED THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
    """)
    return audit(spark, day, scheduled=scheduled)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    spark = SparkSession.builder.appName("load-raw-to-iceberg").getOrCreate()
    try:
        spark.sparkContext.setLogLevel("WARN")
        load_day(spark, args.date)
    finally:
        spark.stop()
