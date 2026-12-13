from math import fsum
from statistics import pstdev

from .trend import classify


class Average:
    """Seed with the first n observations, then apply the specified gain."""

    def __init__(self, n, wilder=False):
        self.n = n
        self.alpha = 1 / n if wilder else 2 / (n + 1)
        self.seed = []
        self.value = None

    def update(self, x):
        if x is None:
            return None
        if self.value is None:
            self.seed.append(x)
            if len(self.seed) == self.n:
                self.value = fsum(self.seed) / self.n
        else:
            self.value += self.alpha * (x - self.value)
        return self.value


def indicators(candles):
    """Yield values in chronological order for one interval."""
    averages = {n: Average(n) for n in (12, 20, 26, 50, 200)}
    signal = Average(9)
    gains, losses, atr = (Average(14, wilder=True) for _ in range(3))
    closes, volumes, history50 = [], [], []
    previous = None
    for bar in candles:
        close, high, low = bar["close"], bar["high"], bar["low"]
        ema = {n: avg.update(close) for n, avg in averages.items()}
        macd = None if ema[26] is None else ema[12] - ema[26]
        line = signal.update(macd)
        rsi = None
        tr = high - low
        if previous is not None:
            change = close - previous
            gain = gains.update(max(change, 0))
            loss = losses.update(max(-change, 0))
            if gain is not None:
                rsi = 100 * gain / (gain + loss) if gain + loss else 50.0
            tr = max(tr, abs(high - previous), abs(low - previous))
        previous = close
        closes = closes[-19:] + [close]
        volumes = volumes[-19:] + [bar["volume"]]
        mid = upper = lower = volume = None
        if len(closes) == 20:
            mid = fsum(closes) / 20
            width = 2 * pstdev(closes)
            upper, lower = mid + width, mid - width
            volume = fsum(volumes) / 20
        trend = classify(close, ema[50], ema[200], history50[0] if len(history50) == 5 else None)
        history50 = history50[-4:] + [ema[50]]
        yield dict(close=close, ema_20=ema[20], ema_50=ema[50], ema_200=ema[200],
                   rsi_14=rsi, macd=macd, macd_signal=line,
                   macd_hist=None if line is None else macd - line,
                   bb_mid=mid, bb_upper=upper, bb_lower=lower,
                   atr_14=atr.update(tr), volume_sma_20=volume, trend=trend)
