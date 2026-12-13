import json
from datetime import date
from unittest.mock import Mock, patch

import pytest
import requests

from src.ingest import binance
from src.ingest.run import ingest_day, validate_day

DAY = date(2025, 1, 31)
START = 1738281600000


def rows(first, stop):
    return [[t, "10", "12", "9", "11", "0", t + 59999, "0", 2, "0", "0", "0"]
            for t in range(START + first * 60000, START + stop * 60000, 60000)]


def response(data, status=200):
    result = requests.Response()
    result.status_code = status
    result._content = json.dumps(data).encode()
    return result


@pytest.fixture
def get(monkeypatch):
    mock = Mock()
    monkeypatch.setattr(binance.requests, "get", mock)
    return mock


def test_pagination(get):
    get.side_effect = [response(rows(0, 1000)), response(rows(1000, 1440))]
    frame = binance.fetch_day(DAY)
    assert validate_day(frame, DAY)["valid"]
    assert frame.source.eq("binance").all()
    assert str(frame.ingested_at.dt.tz) == "UTC"
    for call, offset in zip(get.call_args_list, [0, 1000], strict=True):
        assert call.kwargs["params"] == dict(symbol="BTCUSDT", interval="1m",
            startTime=START + offset * 60000, endTime=START + 86399999, limit=1000)
        assert call.kwargs["timeout"]


@pytest.mark.parametrize("status", [418, 429])
def test_retry(get, status):
    limited = response({}, status)
    limited.headers["Retry-After"] = "18"
    get.side_effect = [requests.Timeout(), response({}, 503), limited, response([])]
    with patch("src.ingest.binance.time.sleep") as sleep:
        assert binance.fetch_day(DAY).empty
        assert [c.args[0] for c in sleep.call_args_list] == [1, 2, 18]


def test_http_failure(get):
    get.return_value = response({}, 400)
    with pytest.raises(requests.HTTPError):
        binance.fetch_day(DAY)
    assert get.call_count == 1


def test_retry_cap(get):
    get.return_value = response({}, 429)
    with patch("src.ingest.binance.time.sleep"), pytest.raises(requests.HTTPError):
        binance.fetch_day(DAY)
    assert get.call_count == binance.ATTEMPTS


def test_page_cap(get):
    get.side_effect = [response(rows(i, i + 1)) for i in range(binance.MAX_PAGES)]
    with pytest.raises(RuntimeError, match="pages"):
        binance.fetch_day(DAY)


def test_invalid_partition_only_writes_report(get):
    page = rows(0, 1000)
    page[1] = page[0].copy()
    page[2][2] = "8"
    page[3][4] = "0"
    page[4][5] = "-1"
    get.side_effect = [response(page), response(rows(1000, 1439)), response([])]
    client = Mock()
    with pytest.raises(ValueError, match="missing minutes"):
        ingest_day(DAY, client)
    client.put_object.assert_called_once()
    obj = client.put_object.call_args.kwargs
    assert obj["Bucket"] == "raw"
    assert obj["Key"] == "binance/BTCUSDT/1m/date=2025-01-31/_validation.json"
    report = json.loads(obj["Body"])
    assert report["missing_minutes"] == ["2025-01-31T00:01:00+00:00",
                                         "2025-01-31T23:59:00+00:00"]
    assert set(report["errors"]) == {"duplicate open_time", "missing minutes",
        "wrong row count", "invalid prices", "high below low", "invalid volume"}
