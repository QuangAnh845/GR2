"""Run with spark-submit in the project's Spark image or pytest with Iceberg jars."""
import sys
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "spark_jobs"))


class IcebergTest(unittest.TestCase):
    def test_merge(self):
        try:
            from pyspark.sql import SparkSession
        except ImportError:
            self.skipTest("Run with spark-submit in the Spark image")
        from load_raw_to_iceberg import audit, load_day, load_days

        day = date(2025, 1, 31)
        with TemporaryDirectory() as tmp:
            spark = (SparkSession.builder.master("local[2]")
                     .config("spark.sql.extensions",
                             "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
                     .config("spark.sql.defaultCatalog", "scratch")
                     .config("spark.sql.catalog.scratch", "org.apache.iceberg.spark.SparkCatalog")
                     .config("spark.sql.catalog.scratch.type", "hadoop")
                     .config("spark.sql.catalog.scratch.warehouse", f"file:{tmp}/warehouse")
                     .config("spark.sql.session.timeZone", "UTC")
                     .config("spark.sql.shuffle.partitions", "2").getOrCreate())
            try:
                spark.sparkContext.setLogLevel("WARN")
                root = f"file:{tmp}/raw"
                for price in (101, 102):
                    spark.sql(f"""
                        SELECT t AS open_time, 100D AS open, 103D AS high, 99D AS low,
                               {price}D AS close, 1D AS volume,
                               t + INTERVAL 59999 MILLISECONDS AS close_time,
                               100D AS quote_volume, 1L AS trade_count,
                               'binance' AS source, current_timestamp() AS ingested_at
                        FROM (SELECT explode(sequence(TIMESTAMP '{day}',
                              TIMESTAMP '{day} 23:59:00', INTERVAL 1 MINUTE)) t)
                    """).write.mode("overwrite").parquet(f"{root}/date={day}")
                    self.assertEqual(load_day(spark, day, root), 1440)
                    self.assertEqual(spark.table("crypto.bitcoin").where(
                        f"close = {price}").count(), 1440)
                self.assertEqual(spark.table("crypto.pipeline_audit").where(
                    "status = 'PASS' AND `rows` = 1440").count(), 2)
                # Cross a month boundary and overlap a previously loaded day.
                tomorrow = day + timedelta(days=1)
                spark.table("crypto.bitcoin").selectExpr(
                    "open_time + INTERVAL 1 DAY AS open_time", "open", "high", "low",
                    "close", "volume", "close_time + INTERVAL 1 DAY AS close_time",
                    "quote_volume", "trade_count", "source", "ingested_at",
                ).write.parquet(f"{root}/date={tomorrow}")
                for _ in range(2):
                    self.assertEqual(load_days(spark, [day, tomorrow], root), 2880)
                    self.assertEqual(spark.table("crypto.bitcoin").count(), 2880)
                    self.assertEqual(spark.table("crypto.pipeline_audit").count(), 3)
                spark.sql("DELETE FROM crypto.bitcoin WHERE open_time = "
                          "TIMESTAMP '2025-01-31 12:34:00'")
                with self.assertRaisesRegex(ValueError, "2025-01-31 12:34:00"):
                    audit(spark, day)
                self.assertEqual(spark.table("crypto.pipeline_audit").where(
                    "status = 'FAIL' AND `rows` = 1439").count(), 1)
            finally:
                spark.stop()


if __name__ == "__main__":
    unittest.main()
