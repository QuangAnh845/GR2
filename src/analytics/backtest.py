"""Daily long-only simulation. Decisions become actionable at a later open."""
from dataclasses import dataclass
from datetime import timedelta
from math import isfinite


@dataclass(frozen=True)
class Config:
    fee: float = 0.001
    capital: float = 10000.0
    train_fraction: float = 0.70
    delay_days: int = 1

    def __post_init__(self):
        if not 0 <= self.fee < 1 or not 0 < self.train_fraction < 1:
            raise ValueError("Invalid fee or train fraction")
        if not isfinite(self.capital) or self.capital <= 0 or self.delay_days < 1:
            raise ValueError("Capital must be positive and execution must follow the signal")


def drawdown(values):
    peak = worst = 0.0
    for value in values:
        peak = max(peak, value)
        worst = max(worst, 1 - value / peak)
    return worst


def simulate(bars, config=Config()):
    """Simulate a standalone segment, starting flat and settling at its last close."""
    if not bars:
        raise ValueError("No daily candles")
    cash = config.capital
    fee = config.fee
    position = None
    trades, curve = [], []
    benchmark_units = cash / (bars[0]["open"] * (1 + fee))
    for i, bar in enumerate(bars):
        day = bar["date"]
        if i and day != bars[i - 1]["date"] + timedelta(days=1):
            raise ValueError(f"Duplicate, missing or unordered daily candle near {day}")
        if bar["signal"] not in ("BUY", "HOLD", "SELL"):
            raise ValueError(f"Invalid or missing signal on {day}")
        action = bars[i - config.delay_days]["signal"] if i >= config.delay_days else "HOLD"
        if action == "BUY" and position is None:
            units = cash / (bar["open"] * (1 + fee))
            position = dict(entry_date=str(day), entry_price=bar["open"], units=units,
                            entry_fee=units * bar["open"] * fee, cost=cash)
            cash = 0.0

        last = i == len(bars) - 1
        if position and (action == "SELL" or last):
            at_open = action == "SELL"
            price = bar["open"] if at_open else bar["close"]
            gross = position["units"] * price
            cash = gross * (1 - fee)
            pnl = cash - position["cost"]
            trades.append(dict(**position, exit_date=str(day), exit_price=price,
                               exit_reason="SELL" if at_open else "FINAL_CLOSE",
                               exit_fee=gross * fee, pnl=pnl, trade_return=pnl / position["cost"]))
            position = None

        equity = position["units"] * bar["close"] if position else cash
        benchmark = benchmark_units * bar["close"] * (1 - fee if last else 1)
        curve.append(dict(date=str(day), equity=equity, buy_hold=benchmark))

    n = len(trades)
    profit = sum(max(t["pnl"], 0) for t in trades)
    loss = sum(max(-t["pnl"], 0) for t in trades)
    total = cash / config.capital - 1
    passive = curve[-1]["buy_hold"] / config.capital - 1
    notes = []
    if total < passive:
        notes.append("The strategy earned less than buying and holding Bitcoin after fees.")
    if not n:
        notes.append("No completed trades. Trade statistics are unavailable.")
    if len(bars) == 1:
        notes.append("One day cannot support next-open execution or a train/test split.")
    return dict(period_start=bars[0]["date"], period_end=bars[-1]["date"],
                days=len(bars), trade_count=n, final_equity=cash,
                win_rate=sum(t["pnl"] > 0 for t in trades) / n if n else None,
                total_return=total, annualized_return=(1 + total) ** (365 / len(bars)) - 1,
                max_drawdown=drawdown([config.capital] + [p["equity"] for p in curve]),
                average_trade_return=sum(t["trade_return"] for t in trades) / n if n else None,
                profit_factor=profit / loss if loss else None, buy_hold_return=passive,
                note=" ".join(notes), trades=trades, equity_curve=curve)


def backtest(bars, config=Config()):
    for bar in bars:
        for key in ("open", "close"):
            if bar[key] is None or not isfinite(bar[key]) or bar[key] <= 0:
                raise ValueError(f"Invalid {key} on {bar['date']}")
    results = {"all": simulate(bars, config)}
    if len(bars) >= 2:
        split = max(1, min(len(bars) - 1, int(len(bars) * config.train_fraction)))
        results["train"] = simulate(bars[:split], config)
        results["test"] = simulate(bars[split:], config)
    return results
