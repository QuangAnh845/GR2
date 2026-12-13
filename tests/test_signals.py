import pytest

from src.analytics.signals import (
    SignalConfig, aggregate, bollinger, ema_cross, macd_vote, regime, rsi_vote,
    signals, volume_confirmation,
)


def test_ema_state_and_cross():
    assert ema_cross(2, 1, 1, 1) == (1, "EMA20 vừa cắt lên EMA50.")
    assert ema_cross(1, 2, 2, 1)[0] == -1
    assert "cắt" not in ema_cross(2, 1, 2, 1)[1]
    assert ema_cross(1, 1, None, None)[0] == 0


def test_price_regime():
    assert [regime(p, 100)[0] for p in (99, 100, 101)] == [-1, 0, 1]


def test_rsi():
    assert rsi_vote(29, 28)[0] == 1
    assert rsi_vote(71, 72)[0] == -1
    for now, old in [(30, 29), (70, 71), (29, 29), (28, 29), (80, 75)]:
        assert rsi_vote(now, old)[0] == 0


def test_histogram():
    assert macd_vote(1, -1)[0] == 1
    assert macd_vote(-2, -1)[0] == -1
    for now, old in [(1, 2), (-1, -2), (0, 1), (2, 2)]:
        assert macd_vote(now, old)[0] == 0


def test_bands_require_matching_trend():
    assert bollinger(11, 5, 10, "UPTREND")[0] == 1
    assert bollinger(4, 5, 10, "DOWNTREND")[0] == -1
    for price in (5, 10, 4):
        assert bollinger(price, 5, 10, "UPTREND")[0] == 0
    assert bollinger(11, 5, 10, "SIDEWAYS")[0] == 0


def test_volume_never_votes():
    for score in (-3, 0, 3):
        assert volume_confirmation(110, 100, score)[0] == 0
    assert "chưa xác nhận" in volume_confirmation(100, 100, 3)[1]
    assert "giảm" in volume_confirmation(101, 100, -3)[1]


@pytest.mark.parametrize("votes,t,expected,n", [
    ([1, 1, 1, 0, 0], 3, "BUY", 3),
    ([-1, -1, -1, 0, 0], 3, "SELL", 3),
    ([1, 1, 1, -1, 0], 3, "HOLD", 1),
    ([1, 1, 1, -1, 0], 2, "BUY", 3),
    ([-1, -1, 0, 0, None], 3, "HOLD", 2),
    ([None] * 5, 3, "HOLD", 0),
])
def test_thresholds(votes, t, expected, n):
    result = aggregate(votes, t)
    assert (result["signal"], result["agree_count"], result["total_rules"]) == (expected, n, 5)


def test_no_look_ahead():
    first = dict(ema_20=1, ema_50=2, rsi_14=25, macd_hist=-1)
    second = dict(ema_20=3, ema_50=2, rsi_14=26, macd_hist=1, volume=20, volume_sma_20=10)
    past = list(signals([first, second]))
    assert past[1]["signal"] == "BUY"
    assert len(past[1]["reasons"]) == 6
    for future in (first, second):
        assert list(signals([first, second, future]))[:2] == past
    assert list(signals([first, second], SignalConfig(4)))[1]["signal"] == "HOLD"
    with pytest.raises(ValueError):
        SignalConfig(0)
