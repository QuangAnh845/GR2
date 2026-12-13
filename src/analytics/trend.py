def classify(close, ema50, ema200, previous50, threshold=0.001):
    """previous50 is EMA50 five completed candles ago."""
    if None in (ema50, ema200, previous50) or previous50 <= 0:
        return "SIDEWAYS"
    if close > ema50 > ema200 and ema50 > previous50 * (1 + threshold):
        return "UPTREND"
    if close < ema50 < ema200 and ema50 < previous50 * (1 - threshold):
        return "DOWNTREND"
    return "SIDEWAYS"
