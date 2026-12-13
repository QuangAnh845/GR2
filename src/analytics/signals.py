"""Versioned close-of-candle rules. Input rows must be chronological."""
from dataclasses import dataclass

RULE_VERSION = "v1"


@dataclass(frozen=True)
class SignalConfig:
    threshold: int = 3
    include_hourly: bool = False

    def __post_init__(self):
        if not 1 <= self.threshold <= 5:
            raise ValueError("threshold must be between 1 and 5")


def ema_cross(fast, slow, old_fast, old_slow):
    if fast == slow:
        return 0, "EMA20 bằng EMA50."
    if fast > slow:
        crossed = None not in (old_fast, old_slow) and old_fast <= old_slow
        return 1, "EMA20 vừa cắt lên EMA50." if crossed else "EMA20 nằm trên EMA50."
    crossed = None not in (old_fast, old_slow) and old_fast >= old_slow
    return -1, "EMA20 vừa cắt xuống EMA50." if crossed else "EMA20 nằm dưới EMA50."


def regime(close, ema200):
    if close > ema200:
        return 1, "Giá đóng cửa trên EMA200."
    if close < ema200:
        return -1, "Giá đóng cửa dưới EMA200."
    return 0, "Giá đóng cửa bằng EMA200."


def rsi_vote(current, previous):
    if previous < current < 30:
        return 1, "RSI dưới 30 và đang hồi phục."
    if previous > current > 70:
        return -1, "RSI trên 70 và đang giảm."
    return 0, "RSI chưa cho thấy đảo chiều trong vùng quá mua hoặc quá bán."


def macd_vote(current, previous):
    if current > 0 and current > previous:
        return 1, "Histogram MACD dương và tăng."
    if current < 0 and current < previous:
        return -1, "Histogram MACD âm và giảm."
    return 0, "Histogram MACD chưa xác nhận đà tăng hoặc giảm."


def bollinger(close, lower, upper, trend):
    if lower <= close <= upper:
        return 0, "Giá nằm trong dải Bollinger."
    if close > upper:
        if trend == "UPTREND":
            return 1, "Giá vượt dải trên theo xu hướng tăng."
        return 0, "Giá vượt dải trên nhưng chưa có xu hướng tăng xác nhận."
    if trend == "DOWNTREND":
        return -1, "Giá thủng dải dưới theo xu hướng giảm."
    return 0, "Giá thủng dải dưới nhưng chưa có xu hướng giảm xác nhận."


def volume_confirmation(volume, average, score):
    if score == 0:
        return 0, "Không có hướng rõ ràng để khối lượng xác nhận."
    if volume > average:
        direction = "tăng" if score > 0 else "giảm"
        return 0, f"Khối lượng vượt SMA20, xác nhận thiên hướng {direction}."
    return 0, "Khối lượng không vượt SMA20, chưa xác nhận hướng giá."


def aggregate(votes, threshold):
    score = sum(v for v in votes if v is not None)
    direction = 1 if score >= threshold else -1 if score <= -threshold else 0
    return dict(signal={1: "BUY", -1: "SELL", 0: "HOLD"}[direction],
                score=score, agree_count=votes.count(direction), total_rules=len(votes))


def evaluate(row, previous, config=SignalConfig()):
    votes, reasons = [], []

    def apply(name, rule, *args):
        if any(x is None for x in args):
            votes.append(None)
            reasons.append(f"{name}: chưa đủ dữ liệu.")
        else:
            vote, reason = rule(*args)
            votes.append(vote)
            reasons.append(f"{vote:+d} {reason}")

    apply("EMA20/50", lambda fast, slow: ema_cross(
        fast, slow, previous.get("ema_20"), previous.get("ema_50")),
        row.get("ema_20"), row.get("ema_50"))
    apply("EMA200", regime, row.get("close"), row.get("ema_200"))
    apply("RSI", rsi_vote, row.get("rsi_14"), previous.get("rsi_14"))
    apply("MACD", macd_vote, row.get("macd_hist"), previous.get("macd_hist"))
    apply("Bollinger", bollinger, row.get("close"), row.get("bb_lower"),
          row.get("bb_upper"), row.get("trend"))
    result = aggregate(votes, config.threshold)
    if row.get("volume") is None or row.get("volume_sma_20") is None:
        reasons.append("Khối lượng: chưa đủ dữ liệu.")
    else:
        reasons.append(volume_confirmation(row["volume"], row["volume_sma_20"], result["score"])[1])
    return dict(**result, reasons=reasons, rule_version=f"{RULE_VERSION}-T{config.threshold}")


def signals(rows, config=SignalConfig()):
    previous = {}
    for row in rows:
        yield evaluate(row, previous, config)
        previous = row
