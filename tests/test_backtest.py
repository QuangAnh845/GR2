from datetime import date, timedelta

import pytest

from src.analytics.backtest import Config, backtest, drawdown


def daily(*rows):
    return [dict(date=date(2024, 1, 1) + timedelta(days=i), open=o, close=c, signal=s)
            for i, (o, c, s) in enumerate(rows)]


def test_two_round_trips_at_next_open():
    bars = daily((80, 90, "BUY"), (100, 110, "SELL"), (120, 99, "BUY"),
                 (100, 92, "SELL"), (90, 95, "BUY"))
    result = backtest(bars, Config(fee=0, capital=1000))["all"]
    assert result["trade_count"] == 2
    assert [t["pnl"] for t in result["trades"]] == [200, -120]
    assert result["win_rate"] == 0.5
    assert result["profit_factor"] == pytest.approx(200 / 120)
    assert result["average_trade_return"] == pytest.approx(0.05)
    assert result["total_return"] == pytest.approx(0.08)
    assert result["annualized_return"] == pytest.approx(1.08 ** 73 - 1)
    assert result["buy_hold_return"] == pytest.approx(95 / 80 - 1)
    assert "earned less" in result["note"]


def test_fees_and_terminal_exit():
    bars = daily((100, 95, "BUY"), (100, 110, "BUY"), (105, 120, "HOLD"))
    result = backtest(bars, Config(fee=0.01, capital=1010))["all"]
    trade, = result["trades"]
    assert trade["entry_fee"] == 10
    assert trade["exit_fee"] == 12
    assert trade["exit_reason"] == "FINAL_CLOSE"
    assert result["final_equity"] == pytest.approx(1188)
    assert result["buy_hold_return"] == pytest.approx(1188 / 1010 - 1)
    assert result["profit_factor"] is None


def test_no_trades_and_last_signal_not_executed():
    result = backtest(daily((100, 101, "SELL"), (102, 110, "BUY")))["all"]
    assert result["trades"] == []
    assert result["total_return"] == result["max_drawdown"] == 0
    assert result["win_rate"] is result["average_trade_return"] is result["profit_factor"] is None


def test_drawdown_from_running_peak():
    assert drawdown([100, 120, 90, 130, 104]) == pytest.approx(0.25)


def test_chronological_split_and_no_leakage():
    bars = daily(*([(100, 100, "HOLD")] * 6 + [(100, 100, "BUY")] +
                   [(100, 110, "HOLD")] * 3))
    result = backtest(bars)
    assert result["train"]["period_end"] == date(2024, 1, 7)
    assert result["test"]["period_start"] == date(2024, 1, 8)
    assert result["all"]["trade_count"] == 1
    assert result["test"]["trade_count"] == result["train"]["trade_count"] == 0
    assert list(backtest(bars[:1])) == ["all"]
    with pytest.raises(ValueError, match="missing"):
        backtest(bars[::2])


def test_execution_delay_and_fee_validation():
    bars = daily((100, 100, "BUY"), (102, 105, "HOLD"), (110, 120, "SELL"))
    trade, = backtest(bars, Config(delay_days=2))["all"]["trades"]
    assert trade["entry_price"] == 110
    assert trade["exit_reason"] == "FINAL_CLOSE"
    with pytest.raises(ValueError):
        Config(fee=-0.1)
    with pytest.raises(ValueError):
        Config(delay_days=0)
