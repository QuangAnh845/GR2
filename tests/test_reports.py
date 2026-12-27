import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from jsonschema import ValidationError

from src.reports.contract import validator
from src.reports.daily import publish, render


@pytest.fixture
def data():
    return json.loads((Path(__file__).parent / "fixtures/report.json").read_text(encoding="utf-8"))


def test_offline_report(data):
    html = render(data)
    for text in ("31/01/2025", "Diễn biến giá", "EMA20", "Xu hướng ngày · Tăng",
                 "Mua · BUY", "4/5 chỉ báo đồng thuận", "Giá đóng cửa trên EMA200.",
                 "Hỗ trợ", "Kháng cự", "Kiểm thử chiến lược", "Mua và nắm giữ",
                 "lợi nhuận thấp hơn", "Đây không phải là lời khuyên đầu tư."):
        assert text in html
    assert html.count("<polyline") == 2
    assert "https://" not in html and "<script" not in html


def test_vietnamese_numbers(data):
    html = render(data)
    for text in ("101.234,50", "23.456,79", "98.000,25", "100.700,25", "-1,75%",
                 "11.250,00", "11.560,00", "+12,50%", "+15,60%", "0,10%"):
        assert text in html
    assert "101,234.50" not in html


def test_warmup_and_untrusted_reasons(data):
    data["summary"]["signal"]["reasons"] = ["<script>alert(1)</script>"]
    data["summary"]["levels"]["support"] = []
    data["summary"]["change_24h_pct"] = None
    data["indicators"]["ema_200"] = None
    data["hourly"] = []
    data["backtest"] = None
    html = render(data)
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert "Chưa có kết quả" in html and "Chưa xác nhận" in html
    assert "Chưa đủ 200" in html and "None" not in html


def test_publish_dated_and_latest(data):
    client = Mock()
    publish(client, data, latest=True)
    writes = [call.kwargs for call in client.put_object.call_args_list]
    assert {w["Key"] for w in writes} == {"reports/2025-01-31.html", "reports/latest.html", "latest.html"}
    assert len({w["Body"] for w in writes}) == 1
    client.reset_mock()
    publish(client, data)
    client.put_object.assert_called_once()
    assert client.put_object.call_args.kwargs["Key"] == "reports/2025-01-31.html"


def test_schema_rejects_invalid_fields():
    schema = validator()
    for key, invalid in [("candles_1h.json", [{"open_time": "bad"}]),
                         ("signals.json", [{"signal": "UNKNOWN"}]),
                         ("latest_summary.json", {"last_price": -1}),
                         ("backtest_latest.json", {"trades": "[]"})]:
        with pytest.raises(ValidationError):
            schema.evolve(schema=schema.schema["properties"][key]).validate(invalid)
