from pyspark.sql import SparkSession


def main() -> None:
    spark = SparkSession.builder.appName("create-tables-placeholder").getOrCreate()
    try:
        spark.sql("CREATE NAMESPACE IF NOT EXISTS crypto")
        print("Created Iceberg namespace crypto; domain table creation is a placeholder.")
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
