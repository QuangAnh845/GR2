from pyspark.sql import SparkSession


SCHEMAS = {
    "backtest_results": ("""
        run_id STRING, rule_version STRING, period_start DATE, period_end DATE,
        segment STRING, days INT, trade_count INT, win_rate DOUBLE,
        total_return DOUBLE, annualized_return DOUBLE, max_drawdown DOUBLE,
        average_trade_return DOUBLE, profit_factor DOUBLE, buy_hold_return DOUBLE,
        final_equity DOUBLE, capital DOUBLE, fee DOUBLE, train_fraction DOUBLE,
        delay_days INT, data_source STRING, note STRING, trades STRING, created_at TIMESTAMP
    """, None),
    "bitcoin_signals": ("""
        open_time TIMESTAMP NOT NULL, `interval` STRING NOT NULL,
        signal STRING, score INT, agree_count INT, total_rules INT,
        reasons ARRAY<STRING>, rule_version STRING, created_at TIMESTAMP
    """, "months(open_time)"),
    **{f"bitcoin_ohlc_{period}": ("""
        open_time TIMESTAMP NOT NULL, open DOUBLE, high DOUBLE, low DOUBLE,
        close DOUBLE, volume DOUBLE
    """, "days(open_time)") for period in ("5m", "1h", "1d")},
    "bitcoin_indicators": ("""
        `interval` STRING NOT NULL, open_time TIMESTAMP NOT NULL, close DOUBLE,
        ema_20 DOUBLE, ema_50 DOUBLE, ema_200 DOUBLE, rsi_14 DOUBLE,
        macd DOUBLE, macd_signal DOUBLE, macd_hist DOUBLE, bb_mid DOUBLE,
        bb_upper DOUBLE, bb_lower DOUBLE, atr_14 DOUBLE, volume_sma_20 DOUBLE,
        trend STRING
    """, "months(open_time)"),
    "bitcoin_levels": ("""
        `interval` STRING NOT NULL, open_time TIMESTAMP NOT NULL,
        support ARRAY<DOUBLE>, resistance ARRAY<DOUBLE>
    """, "months(open_time)"),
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
        # A long backfill must not hold hundreds of Parquet writers open per task.
        spark.sql(f"""
            CREATE TABLE IF NOT EXISTS crypto.{name} ({columns})
            USING iceberg {clause}
            TBLPROPERTIES ('format-version'='2', 'write.format.default'='parquet',
                           'write.spark.fanout.enabled'='false',
                           'write.parquet.compression-codec'='zstd')
        """)


if __name__ == "__main__":
    spark = SparkSession.builder.appName("create-crypto-tables").getOrCreate()
    try:
        create_tables(spark)
    finally:
        spark.stop()
