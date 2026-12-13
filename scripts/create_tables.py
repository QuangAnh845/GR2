from pyspark.sql import SparkSession


SCHEMAS = {
    "bitcoin": ("""
        open_time TIMESTAMP NOT NULL, open DOUBLE, high DOUBLE, low DOUBLE,
        close DOUBLE, volume DOUBLE, close_time TIMESTAMP, quote_volume DOUBLE,
        trade_count BIGINT, source STRING, ingested_at TIMESTAMP
    """, "days(open_time)"),
    "pipeline_audit": ("""
        `date` DATE, `rows` BIGINT, status STRING, checked_at TIMESTAMP
    """, None),
    "indicators": ("""
        open_time TIMESTAMP NOT NULL, sma_20 DOUBLE, ema_20 DOUBLE,
        rsi_14 DOUBLE, macd DOUBLE, macd_signal DOUBLE, computed_at TIMESTAMP
    """, "days(open_time)"),
    "signals": ("""
        open_time TIMESTAMP NOT NULL, strategy STRING, signal INT,
        reason STRING, generated_at TIMESTAMP
    """, "days(open_time)"),
    "backtest": ("""
        run_id STRING, strategy STRING, start_date DATE, end_date DATE,
        initial_capital DOUBLE, final_equity DOUBLE, total_return DOUBLE,
        max_drawdown DOUBLE, sharpe_ratio DOUBLE, trade_count BIGINT,
        created_at TIMESTAMP
    """, None),
}


def create_tables(spark):
    spark.sql("CREATE NAMESPACE IF NOT EXISTS crypto")
    for name, (columns, partition) in SCHEMAS.items():
        clause = f"PARTITIONED BY ({partition})" if partition else ""
        spark.sql(f"""
            CREATE TABLE IF NOT EXISTS crypto.{name} ({columns})
            USING iceberg {clause}
            TBLPROPERTIES ('format-version'='2', 'write.format.default'='parquet',
                           'write.parquet.compression-codec'='zstd')
        """)


if __name__ == "__main__":
    spark = SparkSession.builder.appName("create-crypto-tables").getOrCreate()
    try:
        create_tables(spark)
    finally:
        spark.stop()
