import math

import pytest

from src.analytics.indicators import indicators
from src.analytics.levels import levels
from src.analytics.trend import classify


def bars(prices):
    return [dict(close=float(p), high=p + 1., low=p - 1., volume=2. * p) for p in prices]


def test_ramp_seeds_and_bands():
    rows = list(indicators(bars(range(1, 202))))
    for n in (20, 50, 200):
        key = f"ema_{n}"
        assert rows[n-2][key] is None
        assert rows[n-1][key] == (n + 1) / 2
        assert rows[n][key] == (n + 3) / 2
    assert rows[18]["bb_mid"] is rows[18]["volume_sma_20"] is None
    assert rows[19]["bb_mid"] == 10.5
    assert rows[19]["volume_sma_20"] == 21
    assert rows[19]["bb_upper"] == pytest.approx(10.5 + 2 * math.sqrt(33.25))
    assert rows[19]["bb_lower"] == pytest.approx(10.5 - 2 * math.sqrt(33.25))
    assert rows[24]["macd"] is None
    assert rows[25]["macd"] == 20.5 - 13.5
    assert rows[32]["macd_signal"] is None
    assert rows[33]["macd_signal"] == 7
    assert rows[33]["macd_hist"] == 0
    assert rows[199]["trend"] == "UPTREND"


def test_wilder():
    rows = list(indicators(bars([10, 11] * 7 + [10, 12])))
    assert rows[12]["atr_14"] is None
    assert rows[13]["atr_14"] == 2
    assert rows[13]["rsi_14"] is None
    assert rows[14]["rsi_14"] == 50
    assert rows[15]["rsi_14"] == pytest.approx(100 * 8.5 / 15)
    assert rows[15]["atr_14"] == pytest.approx(29 / 14)


def test_future_changes_do_not_rewrite_past():
    prefix = bars([100 + i % 13 for i in range(220)])
    for calc in (indicators, levels):
        assert list(calc(prefix + bars([500, 1, 400])))[:220] == list(calc(prefix))


def test_confirmed_and_clustered():
    result = list(levels(bars([90, 100, 90, 100.2, 91]), window=1))
    assert result[1]["resistance"] == []
    assert result[2]["resistance"] == [101]
    assert result[4]["resistance"] == pytest.approx([101.1])
    assert result[4]["support"] == [89]


@pytest.mark.parametrize("inputs,expected", [
    ((110, 101, 90, 100), "UPTREND"),
    ((80, 99, 110, 100), "DOWNTREND"),
    ((110, 100.05, 90, 100), "SIDEWAYS"),
    ((110, 101, 105, 100), "SIDEWAYS"),
    ((110, 101, None, 100), "SIDEWAYS"),
])
def test_trend(inputs, expected):
    assert classify(*inputs) == expected
