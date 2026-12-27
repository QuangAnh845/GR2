import io
import json
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi.testclient import TestClient

from src.web.main import create_app


@pytest.fixture
def client():
    store = Mock()
    files = {}
    def read(Bucket, Key):
        assert Bucket == "serving"
        if Key not in files:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        value = files[Key]
        return {"Body": io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())}
    store.get_object.side_effect = read
    with TestClient(create_app(store)) as api:
        yield api, files, store


def signal(day):
    time = f"2025-01-{day:02d}T00:00:00Z"
    return dict(open_time=time, interval="1d", signal="HOLD", score=0, agree_count=2,
                total_rules=5, reasons=["Chưa đủ dữ liệu."], rule_version="v1-T3", created_at=time)


def test_summary_signals_and_limits(client):
    api, files, _ = client
    files["signals.json"] = [signal(i) for i in range(1, 4)]
    files["latest_summary.json"] = dict(as_of="2025-01-03", last_price=100,
        change_24h_pct=None, trend="SIDEWAYS", signal=signal(3),
        levels=dict(interval="1d", open_time=signal(3)["open_time"], support=[], resistance=[]))
    assert api.get("/api/summary").json() == files["latest_summary.json"]
    assert api.get("/api/signals?limit=2").json() == [signal(2), signal(3)]
    assert api.get("/api/signals?limit=0").status_code == 422
    files["latest_summary.json"]["signal"]["score"] = 7
    assert api.get("/api/summary").status_code == 502


def test_candles(client):
    api, files, _ = client
    indicators = dict.fromkeys("ema_20 ema_50 ema_200 rsi_14 macd macd_signal macd_hist bb_mid bb_upper bb_lower atr_14 volume_sma_20".split())
    indicators["trend"] = "SIDEWAYS"
    rows = [dict(open_time=signal(i)["open_time"], open=101, high=110, low=90,
                 close=100, volume=20, indicators=indicators) for i in (1, 2)]
    files["candles_1d.json"] = rows
    files["candles_1h.json"] = []
    assert api.get("/api/candles?interval=1d&limit=1").json() == rows[-1:]
    assert api.get("/api/candles?interval=1h").json() == []
    assert api.get("/api/candles?interval=5m").status_code == 422
    assert api.get("/api/candles?limit=-1").status_code == 422


def test_backtest_and_errors(client):
    api, files, _ = client
    response = api.get("/api/backtest")
    assert response.status_code == 404 and "backtest_latest.json" in response.json()["detail"]
    files["backtest_latest.json"] = None
    assert api.get("/api/backtest").json() is None
    for bad in [b"{", {"trades": "[]"}]:
        files["backtest_latest.json"] = bad
        assert api.get("/api/backtest").status_code == 502


def test_reports(client):
    api, files, store = client
    store.get_paginator.return_value.paginate.return_value = [
        {"Contents": [{"Key": "reports/2025-01-01.html"}, {"Key": "reports/latest.html"}]},
        {"Contents": [{"Key": "reports/2025-02-30.html"}, {"Key": "reports/2025-01-02.html"},
                      {"Key": "reports/2025-01-03.json"}]}]
    reports = api.get("/api/reports").json()
    assert [r["date"] for r in reports] == ["2025-01-02", "2025-01-01"]
    files["reports/2025-01-02.html"] = b"<h1>BTC</h1>"
    response = api.get(reports[0]["url"])
    assert response.text == "<h1>BTC</h1>"
    assert "sandbox" in response.headers["content-security-policy"]
    assert api.get(reports[1]["url"]).status_code == 404


def test_health(client):
    api, _, store = client
    assert api.get("/api/health").json() == {"status": "ok", "bucket": "serving"}
    store.head_bucket.side_effect = EndpointConnectionError(endpoint_url="http://private")
    response = api.get("/api/health")
    assert response.status_code == 503 and "private" not in response.text
