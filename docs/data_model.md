# Crypto lakehouse

The default Iceberg catalog is `lakehouse`. All five tables use Iceberg v2
and Parquet with Zstandard compression. Timestamps are UTC. Minute tables
use hidden `days(open_time)` partitions. Keys below are logical keys, not
Iceberg uniqueness constraints. The asset is always Binance spot BTCUSDT.

## crypto.bitcoin

One row per minute, merged by open_time.

| Column | Type | Meaning |
| --- | --- | --- |
| open_time | TIMESTAMP | Inclusive UTC minute start |
| open | DOUBLE | First trade price in USDT per BTC |
| high | DOUBLE | Highest trade price |
| low | DOUBLE | Lowest trade price |
| close | DOUBLE | Last trade price |
| volume | DOUBLE | BTC traded |
| close_time | TIMESTAMP | Inclusive end of the candle |
| quote_volume | DOUBLE | USDT traded |
| trade_count | BIGINT | Number of trades |
| source | STRING | Exchange identifier, binance |
| ingested_at | TIMESTAMP | Time the extractor collected this candle |

## crypto.pipeline_audit

Append one row per completed post-merge check, including repeated loads.
A failed check records FAIL and raises with the missing UTC minutes.
The merge and audit are separate commits. Check failures do not roll back data.
Input errors before the merge do not create audit rows.

| Column | Type | Meaning |
| --- | --- | --- |
| date | DATE | UTC partition checked |
| rows | BIGINT | Rows in that day after merge |
| status | STRING | PASS for all 1,440 minutes and no table-wide duplicates, otherwise FAIL |
| checked_at | TIMESTAMP | Check execution time |

## crypto.indicators

One row per open_time. Use closing prices through that candle and nulls
until each indicator has enough history.

| Column | Type | Meaning |
| --- | --- | --- |
| open_time | TIMESTAMP | Corresponding Bitcoin minute |
| sma_20 | DOUBLE | Simple average over 20 minutes |
| ema_20 | DOUBLE | Exponential average over 20 minutes |
| rsi_14 | DOUBLE | 14-period relative strength index from 0 to 100 |
| macd | DOUBLE | 12-period EMA minus 26-period EMA |
| macd_signal | DOUBLE | 9-period EMA of MACD |
| computed_at | TIMESTAMP | Calculation time |

## crypto.signals

One decision per (strategy, open_time).

| Column | Type | Meaning |
| --- | --- | --- |
| open_time | TIMESTAMP | Candle used for the decision, available after close |
| strategy | STRING | Strategy and parameter version |
| signal | INT | 1 buy, 0 hold, -1 sell |
| reason | STRING | Rule that produced the decision |
| generated_at | TIMESTAMP | Decision generation time |

## crypto.backtest

One summary per run_id.

| Column | Type | Meaning |
| --- | --- | --- |
| run_id | STRING | Unique simulation identifier |
| strategy | STRING | Strategy version matching signals |
| start_date | DATE | First UTC day included |
| end_date | DATE | Last UTC day included |
| initial_capital | DOUBLE | Starting USDT |
| final_equity | DOUBLE | Final portfolio value in USDT after costs |
| total_return | DOUBLE | Final equity divided by initial capital minus one |
| max_drawdown | DOUBLE | Largest fractional decline from a prior peak, positive magnitude |
| sharpe_ratio | DOUBLE | Annualized daily Sharpe, zero risk-free rate, 365 days per year |
| trade_count | BIGINT | Number of executed orders |
| created_at | TIMESTAMP | Time the simulation completed |

## Run from the project root

The Spark image includes Hadoop S3A for raw Parquet. It uses the MinIO
endpoint from the Iceberg catalog and AWS credentials supplied by Compose.
The loader initializes missing tables automatically. To initialize only,
run scripts/create_tables.py with spark-submit in the same container.

```powershell
docker compose build spark-master
docker compose up -d spark-master
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/scripts/create_tables.py
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/src/spark_jobs/load_raw_to_iceberg.py --date 2025-01-31
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/tests/test_iceberg.py
```

The local test uses a temporary filesystem warehouse and a separate Hadoop catalog.
