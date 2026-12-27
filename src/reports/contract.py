import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


@lru_cache
def validator():
    doc = Path(__file__).resolve().parents[2] / "docs" / "api_schema.md"
    schema = json.loads(doc.read_text(encoding="utf-8").split("```json\n", 1)[1].split("```", 1)[0])
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def validate(files):
    validator().validate(files)
    encode(files)
    for key in ("candles_1h.json", "candles_1d.json", "signals.json"):
        times = [r["open_time"] for r in files[key]]
        if times != sorted(set(times)):
            raise ValueError(f"{key}: duplicate or unordered timestamps")
    summary = files["latest_summary.json"]
    daily, signals = files["candles_1d.json"], files["signals.json"]
    if (not daily or not signals or summary["signal"] != signals[-1]
            or daily[-1]["open_time"] != signals[-1]["open_time"]
            or summary["as_of"] != daily[-1]["open_time"][:10]
            or summary["last_price"] != daily[-1]["close"]
            or summary["trend"] != daily[-1]["indicators"]["trend"]):
        raise ValueError("Summary, last daily candle and signal must describe the same close")
    run = files["backtest_latest.json"]
    if run and (len(run["trades"]) != run["metrics"]["trade_count"]
                or len(run["equity_curve"]) != run["metrics"]["days"]):
        raise ValueError("Backtest series do not match the stored metrics")


def put(client, key, data):
    client.put_object(Bucket="serving", Key=key, Body=encode(data),
                      ContentType="application/json; charset=utf-8")


def get(client, key):
    response = client.get_object(Bucket="serving", Key=key)
    with response["Body"] as body:
        return json.loads(body.read())
