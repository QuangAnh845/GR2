# BTCUSDT serving API

The serving bucket contains five UTF-8 JSON objects at the root. The exporter
validates the entire set **before** overwriting any of these keys. The properties
of the schema below are file names. Each file contains its property value,
without a filename wrapper. The exporter reads the fenced schema below
directly. Each overwrite is atomic per object, not across all five keys.

| Object | Content |
| --- | --- |
| `latest_summary.json` | Latest complete UTC daily close (USDT), percentage change from the previous UTC daily close, daily trend and decision. Change is null if the preceding day is absent. Levels use the last hourly candle when daily pivots are empty. Check levels.interval. |
| `candles_1h.json` | Up to N hourly OHLCV candles and indicators, oldest first. |
| `candles_1d.json` | Up to N daily OHLCV candles and indicators, oldest first. |
| `signals.json` | Up to N daily signals, oldest first. Agreement is a vote count. |
| `backtest_latest.json` | Latest eligible full-period run (greatest period_end through as_of, then created_at), with net metrics, daily equity and closed trades. JSON null before the first run. |

N defaults to 200. Timestamps are UTC candle starts. Prices and equity use
USDT, volumes use BTC. Only change_24h_pct is in percentage points. All
backtest returns, fees, drawdowns and win rates are fractions. Warm-up values
and undefined statistics are null. See [the data model](data_model.md) for
formulas. Historical renders use information through each day's close.
The latest HTML is available at both `latest.html` and `reports/latest.html`.
Dated copies use `reports/YYYY-MM-DD.html`.

## Generate a report

After loading the Iceberg tables and running the indicator and signal jobs,
use these commands from the project root. The standalone job renders the
latest day and accepts repeated `--date YYYY-MM-DD` options for older days.
Airflow runs this export before its optional weekly backtest, refreshes
the backtest file after the weekly run and renders HTML in generate_report.

```powershell
docker compose build spark-master
docker compose up -d --wait spark-worker
docker compose exec -T spark-master /opt/spark/bin/spark-submit --master 'local[2]' /opt/spark/src/spark_jobs/export_serving.py --limit 200
python -m pytest -q tests/test_reports.py
```

## JSON Schema (Draft 2020-12)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": ["latest_summary.json","candles_1h.json","candles_1d.json","signals.json","backtest_latest.json"],
  "properties": {
    "latest_summary.json": {"$ref":"#/$defs/summary"},
    "candles_1h.json": {
      "type": "array",
      "items": {"$ref":"#/$defs/candle"}
    },
    "candles_1d.json": {
      "type": "array",
      "items": {"$ref":"#/$defs/candle"}
    },
    "signals.json": {
      "type": "array",
      "items": {"$ref":"#/$defs/signal"}
    },
    "backtest_latest.json": {
      "anyOf": [
        {"$ref":"#/$defs/backtest"},
        {"type":"null"}
      ]
    }
  },
  "$defs": {
    "signal": {
      "type": "object",
      "additionalProperties": false,
      "required": ["open_time","interval","signal","score","agree_count","total_rules","reasons","rule_version","created_at"],
      "properties": {
        "open_time": {"type":"string","format":"date-time","pattern":"Z$"},
        "interval": {"const":"1d"},
        "signal": {"enum":["BUY","SELL","HOLD"]},
        "score": {"type":"integer","minimum":-5,"maximum":5},
        "agree_count": {"type":"integer","minimum":0,"maximum":5},
        "total_rules": {"const":5},
        "reasons": {
          "type": "array",
          "items": {"type":"string"},
          "minItems": 1
        },
        "rule_version": {"type":"string"},
        "created_at": {"type":"string","format":"date-time","pattern":"Z$"}
      }
    },
    "levels": {
      "type": "object",
      "additionalProperties": false,
      "required": ["interval","open_time","support","resistance"],
      "properties": {
        "interval": {"enum":["1h","1d"]},
        "open_time": {"type":"string","format":"date-time","pattern":"Z$"},
        "support": {
          "type": "array",
          "items": {"type":"number","exclusiveMinimum":0}
        },
        "resistance": {
          "type": "array",
          "items": {"type":"number","exclusiveMinimum":0}
        }
      }
    },
    "summary": {
      "type": "object",
      "additionalProperties": false,
      "required": ["as_of","last_price","change_24h_pct","trend","signal","levels"],
      "properties": {
        "as_of": {"type":"string","format":"date"},
        "last_price": {"type":"number","exclusiveMinimum":0},
        "change_24h_pct": {"type":["number","null"]},
        "trend": {"enum":["UPTREND","DOWNTREND","SIDEWAYS"]},
        "signal": {"$ref":"#/$defs/signal"},
        "levels": {"$ref":"#/$defs/levels"}
      }
    },
    "indicators": {
      "type": "object",
      "additionalProperties": false,
      "required": ["ema_20","ema_50","ema_200","rsi_14","macd","macd_signal","macd_hist","bb_mid","bb_upper","bb_lower","atr_14","volume_sma_20","trend"],
      "properties": {
        "ema_20": {"type":["number","null"]},
        "ema_50": {"type":["number","null"]},
        "ema_200": {"type":["number","null"]},
        "rsi_14": {"type":["number","null"]},
        "macd": {"type":["number","null"]},
        "macd_signal": {"type":["number","null"]},
        "macd_hist": {"type":["number","null"]},
        "bb_mid": {"type":["number","null"]},
        "bb_upper": {"type":["number","null"]},
        "bb_lower": {"type":["number","null"]},
        "atr_14": {"type":["number","null"]},
        "volume_sma_20": {"type":["number","null"]},
        "trend": {"enum":["UPTREND","DOWNTREND","SIDEWAYS"]}
      }
    },
    "candle": {
      "type": "object",
      "additionalProperties": false,
      "required": ["open_time","open","high","low","close","volume","indicators"],
      "properties": {
        "open_time": {"type":"string","format":"date-time","pattern":"Z$"},
        "open": {"type":"number","exclusiveMinimum":0},
        "high": {"type":"number","exclusiveMinimum":0},
        "low": {"type":"number","exclusiveMinimum":0},
        "close": {"type":"number","exclusiveMinimum":0},
        "volume": {"type":"number","minimum":0},
        "indicators": {"$ref":"#/$defs/indicators"}
      }
    },
    "metrics": {
      "type": "object",
      "additionalProperties": false,
      "required": ["period_start","period_end","days","trade_count","win_rate","total_return","annualized_return","max_drawdown","average_trade_return","profit_factor","buy_hold_return","final_equity","capital","fee","delay_days","note","data_source"],
      "properties": {
        "period_start": {"type":"string","format":"date"},
        "period_end": {"type":"string","format":"date"},
        "days": {"type":"integer","minimum":1},
        "trade_count": {"type":"integer","minimum":0},
        "win_rate": {"type":["number","null"]},
        "total_return": {"type":"number"},
        "annualized_return": {"type":"number"},
        "max_drawdown": {"type":"number","minimum":0},
        "average_trade_return": {"type":["number","null"]},
        "profit_factor": {"type":["number","null"]},
        "buy_hold_return": {"type":"number"},
        "final_equity": {"type":"number","minimum":0},
        "capital": {"type":"number","exclusiveMinimum":0},
        "fee": {"type":"number","minimum":0},
        "delay_days": {"type":"integer","minimum":0},
        "note": {"type":"string"},
        "data_source": {"type":"string"}
      }
    },
    "point": {
      "type": "object",
      "additionalProperties": false,
      "required": ["date","equity","buy_hold"],
      "properties": {
        "date": {"type":"string","format":"date"},
        "equity": {"type":"number","minimum":0},
        "buy_hold": {"type":"number","minimum":0}
      }
    },
    "trade": {
      "type": "object",
      "additionalProperties": false,
      "required": ["entry_date","entry_price","units","entry_fee","cost","exit_date","exit_price","exit_reason","exit_fee","pnl","trade_return"],
      "properties": {
        "entry_date": {"type":"string","format":"date"},
        "entry_price": {"type":"number","exclusiveMinimum":0},
        "units": {"type":"number","exclusiveMinimum":0},
        "entry_fee": {"type":"number","minimum":0},
        "cost": {"type":"number","exclusiveMinimum":0},
        "exit_date": {"type":"string","format":"date"},
        "exit_price": {"type":"number","exclusiveMinimum":0},
        "exit_reason": {"enum":["SELL","FINAL_CLOSE"]},
        "exit_fee": {"type":"number","minimum":0},
        "pnl": {"type":"number"},
        "trade_return": {"type":"number"}
      }
    },
    "backtest": {
      "type": "object",
      "additionalProperties": false,
      "required": ["run_id","rule_version","metrics","equity_curve","trades"],
      "properties": {
        "run_id": {"type":"string"},
        "rule_version": {"type":"string"},
        "metrics": {"$ref":"#/$defs/metrics"},
        "equity_curve": {
          "type": "array",
          "items": {"$ref":"#/$defs/point"}
        },
        "trades": {
          "type": "array",
          "items": {"$ref":"#/$defs/trade"}
        }
      }
    }
  }
}
```
