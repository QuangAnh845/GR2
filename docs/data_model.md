# Crypto lakehouse

The default Iceberg catalog is `lakehouse`. All tables use Iceberg v2
and Parquet with Zstandard compression. Timestamps are UTC. Minute tables
use hidden `days(open_time)` partitions. Keys below are logical keys, not
Iceberg uniqueness constraints. The asset is always Binance spot BTCUSDT.

The authoritative DDL is [scripts/create_tables.py](../scripts/create_tables.py).
Nine tables are used by the pipeline. The three legacy tables are created
for compatibility and remain empty on a fresh deployment. A standalone smoke
test may create a separate table outside that set. See the [review counts](integration.md).

New tables explicitly disable Spark fanout writes so that a multi-day merge
does not keep a Parquet writer open for every active partition. The range
loader checks the timestamp against each input path's date and merges the
requested days together. It checks global uniqueness once per batch and
counts distinct aligned minutes for each day. Failures include exact missing
timestamps. The audit is committed separately from the merge.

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

Standalone loads append one row per completed post-merge check. Airflow
records a row only when the latest status or count for that day differs
or no check exists, so retries do not duplicate the same result.
A failed check records FAIL and raises with the missing UTC minutes.
The merge and audit are separate commits. Check failures do not roll back data.
Input errors before the merge do not create audit rows.

| Column | Type | Meaning |
| --- | --- | --- |
| date | DATE | UTC partition checked |
| rows | BIGINT | Rows in that day after merge |
| status | STRING | PASS for all 1,440 minutes and no table-wide duplicates, otherwise FAIL |
| checked_at | TIMESTAMP | Check execution time |

## crypto.bitcoin_ohlc_5m, crypto.bitcoin_ohlc_1h, crypto.bitcoin_ohlc_1d

One row per open_time, partitioned by UTC day. Windows start on multiples
of five minutes, the hour or midnight. Each half-open window must have
ended by job start and contain exactly one aligned row for every minute.
Labels are opening times. Values become available only at window end.

| Column | Type | Meaning |
| --- | --- | --- |
| open_time | TIMESTAMP | Window start |
| open | DOUBLE | Earliest minute open in USDT |
| high | DOUBLE | Maximum high |
| low | DOUBLE | Minimum low |
| close | DOUBLE | Latest minute close |
| volume | DOUBLE | Total BTC volume |

## crypto.bitcoin_indicators

Keyed by (interval, open_time), partitioned by month. Calculations use
completed candles in chronological order, skipping missing windows.
No future candle is consulted. Numeric warm-up values are NULL.

| Column | Type | Meaning |
| --- | --- | --- |
| interval | STRING | 1h or 1d |
| open_time | TIMESTAMP | Corresponding OHLC start |
| close | DOUBLE | Closing USDT price |
| ema_20 | DOUBLE | 20-close EMA |
| ema_50 | DOUBLE | 50-close EMA |
| ema_200 | DOUBLE | 200-close EMA |
| rsi_14 | DOUBLE | Wilder relative strength, 0–100 |
| macd | DOUBLE | EMA12 minus EMA26 |
| macd_signal | DOUBLE | EMA9 of valid MACD values, first available on candle 34 |
| macd_hist | DOUBLE | MACD minus signal |
| bb_mid | DOUBLE | Mean of the latest 20 closes |
| bb_upper | DOUBLE | Mid plus two population standard deviations (ddof=0) |
| bb_lower | DOUBLE | Mid minus two population standard deviations |
| atr_14 | DOUBLE | Wilder average of 14 true ranges |
| volume_sma_20 | DOUBLE | Mean BTC volume of the latest 20 candles |
| trend | STRING | UPTREND, DOWNTREND or SIDEWAYS |

EMA(N) starts at the arithmetic mean of the first N valid observations.
Then add 2/(N+1) times (current observation minus previous EMA).
Wilder uses the same seed and gain 1/14. RSI starts with 14 close changes
on candle 15 and equals 100 × smoothed gain / (smoothed gain + smoothed
absolute loss), or 50 when both are zero. True range is high minus low on
the first candle, then max(high, previous close) minus min(low, previous close).

UPTREND requires close > EMA50 > EMA200 and EMA50 rising strictly more
than 0.1% over five candles. DOWNTREND reverses both comparisons and
requires a fall greater than 0.1%. All other cases, including insufficient
history, use SIDEWAYS.

## crypto.bitcoin_levels

Same monthly partition and key as bitcoin_indicators. Each row describes
levels known at that candle's close.

| Column | Type | Meaning |
| --- | --- | --- |
| interval | STRING | 1h or 1d |
| open_time | TIMESTAMP | Start of the candle at which levels were evaluated |
| support | ARRAY<DOUBLE> | Cluster means of confirmed swing lows in USDT |
| resistance | ARRAY<DOUBLE> | Cluster means of confirmed swing highs in USDT |

A pivot must beat all three neighbors on each side strictly. It appears
only when the third subsequent candle closes. Use confirmations from the
last 200 candles. Group sorted prices within 0.5% of each group's minimum,
rank by descending count then ascending price and retain three per side.
Empty arrays mean no confirmations. Override with --swing-window,
--tolerance (fraction) and --limit. Rebuild all dates after rule changes.

Run the following in PowerShell after loading minutes. Omit --date for
initialization, or repeat it for each affected UTC date.

```powershell
docker compose up -d spark-master
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/src/spark_jobs/build_ohlc_indicators.py --date 2025-01-31
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/tests/test_ohlc.py
python -m pytest -q tests/test_analytics.py
```

Spark aggregates only selected minute partitions. The driver replays ordered
hourly and daily history (10,000 candles per 400 days for one asset) in
pure Python to preserve exact recursive seeds across partition boundaries.
Corrections can affect all later values. MERGE compares the suffix from
the earliest affected day, skips equal rows and removes stale results.
Revisit driver memory and checkpoint recursive state before scaling to many assets.

## crypto.indicators (legacy schema, unused by the analytics job)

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

## crypto.bitcoin_signals

One decision per (interval, open_time), partitioned by UTC month. The
opening timestamp labels the candle. Decisions are available only after
the candle closes. Run after refreshing OHLC and indicators.

| Column | Type | Meaning |
| --- | --- | --- |
| open_time | TIMESTAMP | Candle start in UTC |
| interval | STRING | 1d by default, optionally also 1h |
| signal | STRING | BUY, SELL or HOLD |
| score | INT | Sum of five directional votes |
| agree_count | INT | Available votes matching BUY (+1), SELL (−1) or HOLD (0) |
| total_rules | INT | Five directional rules, including those warming up |
| reasons | ARRAY<STRING> | Five Vietnamese explanations and one volume note |
| rule_version | STRING | Rules and threshold, e.g. v1-T3 |
| created_at | TIMESTAMP | Creation or last change of the decision row |

Version v1 compares each candle with the previous completed candle of
the same interval. Missing inputs contribute zero without counting as
agreement. A displayed N/M is a vote count, not a profit probability.

1. EMA20 above/below EMA50 votes +1/−1. Flag a fresh cross if the prior
   ordering was opposite or equal. Equality now is neutral.
2. Close above/below EMA200 votes +1/−1. Equality is neutral.
3. Rising RSI still below 30 votes +1. Falling RSI still above 70 votes −1.
4. A positive and increasing MACD histogram votes +1. Negative and decreasing votes −1.
5. A close above the upper band in UPTREND votes +1. A close below the lower
   band in DOWNTREND votes −1. All other cases for rules 3–5 are neutral.
6. Volume strictly above its 20-candle mean confirms the sign of a nonzero
   score without adding a vote.

SignalConfig defaults to T=3. Scores at least T give BUY, at most −T give
SELL, otherwise HOLD. A rebuild replaces changed decisions for selected
intervals, including when T changes. Unchanged rows retain created_at.

```powershell
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/src/spark_jobs/build_signals.py --threshold 3 --include-hourly
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/src/spark_jobs/build_signals.py --show-only --latest
python -m pytest -q tests/test_signals.py
```

Use --latest 10 to print ten rows per selected interval. A daily-only
build leaves hourly rows untouched.

## crypto.signals (legacy schema)

One decision per (strategy, open_time).

| Column | Type | Meaning |
| --- | --- | --- |
| open_time | TIMESTAMP | Candle used for the decision, available after close |
| strategy | STRING | Strategy and parameter version |
| signal | INT | 1 buy, 0 hold, -1 sell |
| reason | STRING | Rule that produced the decision |
| generated_at | TIMESTAMP | Decision generation time |

## crypto.backtest_results

See [backtest assumptions](backtest.md) and [indicator and signal rules](rules.md).
Run after refreshing daily candles and signals. Each standalone invocation
appends a new run. Airflow merges by weekly-YYYY-MM-DD and segment using
only data through that Sunday. The defaults below are also the settings used for validation.

```powershell
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/src/spark_jobs/run_backtest.py --capital 10000 --fee 0.001 --train-fraction 0.70 --delay-days 1
python -m pytest -q tests/test_backtest.py
```

Input is a continuous UTC daily series with one signal version. The close
of day t determines the order at the open of t+1. A longer configured
delay moves execution to a later open. Orders beyond a segment are ignored.
BUY when flat purchases cash / (open × (1 + fee)) BTC. SELL when long
realizes units × open × (1 − fee). HOLD and repeated entries/exits do
nothing. No leverage, shorts, partial sizing, interest, slippage or spread.
Liquidate any remaining position at the last close with the same exit fee.
Buy-and-hold enters at the first open and exits at the last close with
identical sizing and fees.

Each segment starts flat with fresh capital. The first floor(70% of days)
forms train, the remainder test, with at least one day each. One day yields
only all. No orders or positions cross the split. Historical indicator
state remains available. Split trade counts need not add to the full count.
No rules are fitted or optimized. Daily close marks include paid fees,
and the last mark includes liquidation. Intraday drawdowns are excluded.

| Column | Type | Meaning |
| --- | --- | --- |
| run_id | STRING | UUID shared by segments |
| rule_version | STRING | Exact input signal version |
| period_start, period_end | DATE | Inclusive UTC candle dates |
| segment | STRING | all, train or test |
| days | INT | Daily observations |
| trade_count | INT | Closed round trips, including terminal liquidation |
| win_rate | DOUBLE | Fraction of trades with positive net P&L, null without trades |
| total_return | DOUBLE | Final equity / capital − 1 |
| annualized_return | DOUBLE | (1 + total return) raised to 365 / days, minus one |
| max_drawdown | DOUBLE | Largest fractional decline from running peak including starting capital |
| average_trade_return | DOUBLE | Arithmetic mean of net trade returns, null without trades |
| profit_factor | DOUBLE | Sum of net gains / absolute sum of net losses, null without losses |
| buy_hold_return | DOUBLE | Passive net return over identical dates |
| final_equity, capital | DOUBLE | Ending and starting USDT |
| fee, train_fraction | DOUBLE | Per-side fee and training share as fractions |
| delay_days | INT | Days from signal date to execution date, minimum one |
| data_source | STRING | Input provenance |
| note | STRING | Underperformance or insufficient history notice |
| trades | STRING | JSON array of completed trades |
| created_at | TIMESTAMP | Run time in UTC |

Chart files are JSON arrays under
`s3://serving/backtests/<run_id>/<segment>/`. Each `trades.json` object
contains entry_date, entry_price, entry_fee, units, cost, exit_date,
exit_price, exit_fee, exit_reason (SELL or FINAL_CLOSE), pnl and
trade_return. Each `equity_curve.json` point contains date, equity and
buy_hold. Dates are ISO UTC days, amounts USDT, units BTC, returns fractions.

## crypto.backtest (legacy schema)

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
