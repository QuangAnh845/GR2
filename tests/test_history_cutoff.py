"""Recompute the complete analytics chain without access to candles after t."""
from src.analytics.indicators import indicators
from src.analytics.signals import signals


def test_indicator_and_signal_at_cutoff_match_full_history():
    def compute(candles):
        values = list(indicators(candles))
        decisions = list(signals(dict(row, volume=bar["volume"])
                                 for row, bar in zip(values, candles)))
        assert len(values) == len(decisions) == len(candles)
        return values, decisions

    candles = []
    for i in range(400):
        close = 1000 + i + (i * 17 % 31) - 4 * max(0, i - 260)
        candles.append(dict(close=close, high=close + 3, low=close - 2,
                            volume=100 + i % 13))
    full, decisions = compute(candles)
    # Include warm-up boundaries, mature indicators and the trend reversal.
    for t in (14, 33, 49, 198, 199, 245, 260, 311, 398):
        prefix, truncated = compute(candles[:t + 1])
        assert prefix[-1] == full[t], t
        assert truncated[-1] == decisions[t], t
