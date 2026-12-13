from collections import deque
from statistics import fmean


def cluster(prices, tolerance, limit):
    groups = []
    for price in sorted(prices):
        if not groups or price > groups[-1][0] * (1 + tolerance):
            groups.append([])
        groups[-1].append(price)
    return [fmean(group) for group in sorted(groups, key=len, reverse=True)[:limit]]


def levels(candles, window=3, tolerance=0.005, limit=3, lookback=200):
    """Only publish a pivot once its right-hand neighbors have closed."""
    if window < 1 or tolerance < 0 or limit < 1 or lookback < 1:
        raise ValueError("Invalid swing or cluster configuration")
    recent = deque(maxlen=2 * window + 1)
    lows, highs = deque(), deque()
    for i, bar in enumerate(candles):
        recent.append(bar)
        if len(recent) == recent.maxlen:
            pivot = recent[window]
            others = [b for j, b in enumerate(recent) if j != window]
            if all(pivot["high"] > b["high"] for b in others):
                highs.append((i, pivot["high"]))
            if all(pivot["low"] < b["low"] for b in others):
                lows.append((i, pivot["low"]))
        for points in (lows, highs):
            while points and points[0][0] <= i - lookback:
                points.popleft()
        yield dict(support=cluster([p for _, p in lows], tolerance, limit),
                   resistance=cluster([p for _, p in highs], tolerance, limit))
