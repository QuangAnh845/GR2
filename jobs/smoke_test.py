from pyspark.sql import SparkSession


EXPECTED_ROWS = 3
TABLE = "crypto.smoke_test"


def main() -> None:
    spark = SparkSession.builder.appName("iceberg-smoke-test").getOrCreate()
    try:
        spark.sql("CREATE NAMESPACE IF NOT EXISTS crypto")
        frame = spark.createDataFrame(
            [
                (1, "bitcoin"),
                (2, "ethereum"),
                (3, "solana"),
            ],
            ["id", "asset"],
        )
        frame.writeTo(TABLE).using("iceberg").createOrReplace()

        row_count = spark.table(TABLE).count()
        print(f"SMOKE_TEST_ROW_COUNT={row_count}")
        if row_count != EXPECTED_ROWS:
            raise RuntimeError(
                f"Expected {EXPECTED_ROWS} rows in {TABLE}, found {row_count}"
            )
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
