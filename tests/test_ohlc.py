"""Run via spark-submit inside spark-master."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "spark_jobs"))


class WindowTest(unittest.TestCase):
    def test_complete_windows_only(self):
        try:
            from pyspark.sql import SparkSession
        except ImportError:
            self.skipTest("Requires the Spark image")
        from build_ohlc_indicators import aggregate

        spark = (SparkSession.builder.master("local[2]")
                 .config("spark.sql.session.timeZone", "UTC").getOrCreate())
        try:
            spark.sparkContext.setLogLevel("WARN")
            # Complete, missing, duplicate replacing missing, then still open.
            minutes = spark.sql("""
                SELECT timestamp_seconds(i * 60) open_time, 20-i open, 25+i high,
                       10-i low, 30-i close, i volume
                FROM (SELECT explode(array(4,2,1,0,3, 5,7,8,9,
                      10,11,12,12,14, 15,16,17,18,19)) i)
            """)
            result = aggregate(minutes, 5, datetime.fromtimestamp(1199, timezone.utc))
            self.assertEqual([tuple(r) for r in result.drop("open_time").collect()],
                             [(20, 29, 6, 26, 10)])
        finally:
            spark.stop()


if __name__ == "__main__":
    unittest.main()
