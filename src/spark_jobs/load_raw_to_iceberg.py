import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from create_tables import create_tables


def audit_days(spark, days, scheduled):
    """Check uniqueness globally once and retain the per-day audit contract."""
    table = spark.table("crypto.bitcoin")
    duplicate = table.groupBy("open_time").count().where("count > 1").first()
    scoped = table.withColumn("day", F.to_date("open_time")).where(F.col("day").isin(days))
    stats = {row.day: row for row in scoped.groupBy("day").agg(
        F.count("*").alias("rows"),
        F.min("open_time").cast("string").alias("first"),
        F.max("open_time").cast("string").alias("last"),
        F.countDistinct(F.when(F.col("open_time") == F.date_trunc("minute", "open_time"),
                               F.col("open_time"))).alias("minutes"),
    ).collect()}
    results, failures = [], []
    for day in days:
        row = stats.get(day)
        count = row.rows if row else 0
        valid = (count == 1440 and row.minutes == 1440 and duplicate is None
                 and row.first == f"{day} 00:00:00" and row.last == f"{day} 23:59:00")
        status = "PASS" if valid else "FAIL"
        results.append((day, count, status))
        gaps = []
        if not valid:
            expected = spark.sql(f"""
                SELECT explode(sequence(TIMESTAMP '{day} 00:00:00',
                       TIMESTAMP '{day} 23:59:00', INTERVAL 1 MINUTE)) AS open_time
            """)
            gaps = [r.minute for r in expected.join(scoped, "open_time", "left_anti")
                    .orderBy("open_time").selectExpr("CAST(open_time AS STRING) AS minute").collect()]
            failures.append(f"{day}: {count} rows, missing minutes={gaps}, duplicate={duplicate}")
        print(f"date={day} rows={count} status={status} min={row and row.first} "
              f"max={row and row.last} gaps={gaps} duplicate={duplicate}", flush=True)

    checks = spark.createDataFrame(results, "date DATE, rows LONG, status STRING")
    if scheduled:
        previous = spark.sql("""
            SELECT `date`, `rows`, status FROM (
                SELECT *, row_number() OVER (PARTITION BY `date` ORDER BY checked_at DESC) AS rn
                FROM crypto.pipeline_audit
            ) WHERE rn = 1
        """)
        checks = checks.join(previous, ["date", "rows", "status"], "left_anti")
    checks.withColumn("checked_at", F.current_timestamp()).writeTo("crypto.pipeline_audit").append()
    if failures:
        raise ValueError("; ".join(failures))
    return sum(count for _, count, _ in results)


def audit(spark, day, scheduled=False):
    return audit_days(spark, [day], scheduled)


def load_day(spark, day, root="s3a://raw/binance/BTCUSDT/1m", scheduled=False):
    return load_days(spark, [day], root, scheduled)


def load_days(spark, days, root="s3a://raw/binance/BTCUSDT/1m", scheduled=True):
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
    paths = [f"{root}/date={day}/" for day in days]
    raw = spark.read.option("basePath", root).parquet(*paths)
    if raw.where(F.col("open_time").isNull() |
                 (F.to_date("open_time") != F.to_date("date"))).first():
        raise ValueError(f"{days[0]}..{days[-1]}: null or out-of-day open_time in raw partition")
    duplicate = raw.groupBy("open_time").count().where("count > 1").first()
    if duplicate:
        raise ValueError(f"duplicate raw open_time: {duplicate}")
    raw.select(*columns).createOrReplaceTempView("raw_minutes")
    spark.sql(f"""
        MERGE INTO crypto.bitcoin AS target USING raw_minutes AS incoming
        ON target.open_time = incoming.open_time
           AND target.open_time >= TIMESTAMP '{min(days)}'
           AND target.open_time < TIMESTAMP '{max(days) + timedelta(days=1)}'
        WHEN MATCHED THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
    """)
    return audit_days(spark, days, scheduled)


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
