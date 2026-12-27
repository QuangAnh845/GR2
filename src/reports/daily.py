"""Vietnamese HTML with embedded styles and an inline, data-driven SVG."""
from datetime import date, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined


def number(value, digits=2):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def percent(value):
    if value is None:
        return "—"
    return ("+" if value > 0 else "") + number(value) + "%"


def local_date(value):
    return date.fromisoformat(value).strftime("%d/%m/%Y")


def chart(bars):
    if not bars:
        return None
    prices = [bar["close"] for bar in bars]
    ema = [bar["indicators"]["ema_20"] for bar in bars]
    values = prices + [v for v in ema if v is not None]
    bottom, top = min(values), max(values)
    pad = max((top - bottom) * 0.1, top * 0.0001)
    top, bottom = top + pad, bottom - pad
    times = [datetime.fromisoformat(b["open_time"].replace("Z", "+00:00")) for b in bars]
    span = max(3600, (times[-1] - times[0]).total_seconds())

    def x(i):
        return round(12 + 772 * (times[i] - times[0]).total_seconds() / span, 2)

    def y(value):
        return round(15 + 205 * (top - value) / (top - bottom), 2)

    def segments(series):
        groups = []
        for i, value in enumerate(series):
            if value is None:
                continue
            if not i or series[i-1] is None or (times[i] - times[i-1]).total_seconds() != 3600:
                groups.append([])
            groups[-1].append((x(i), y(value)))
        return [dict(start=g[0][0], end=g[-1][0],
                     points=" ".join(f"{a},{b}" for a, b in g)) for g in groups]

    labels = sorted({round(i * (len(times) - 1) / 4) for i in range(5)})
    return dict(price=segments(prices), ema=segments(ema),
                ticks=[(15 + 205 * j / 4, number(top - j * (top - bottom) / 4, 0))
                       for j in range(5)],
                labels=[(x(i), times[i].strftime("%d/%m %Hh")) for i in labels],
                last=(x(-1), y(prices[-1])), last_ema=ema[-1])


def render(data):
    env = Environment(loader=FileSystemLoader(Path(__file__).parent), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    env.filters.update(num=number, pct=percent, vi_date=local_date)
    return env.get_template("daily.html").render(
        summary=data["summary"], candle=data["candle"], bars=data["hourly"],
        chart=chart(data["hourly"]), bt=data["backtest"],
        data_short=data["indicators"]["ema_200"] is None,
        trend={"UPTREND": "Tăng", "DOWNTREND": "Giảm", "SIDEWAYS": "Đi ngang"},
        action={"BUY": "Mua", "SELL": "Bán", "HOLD": "Giữ nguyên"})


def publish(client, data, latest=False):
    html = render(data).encode("utf-8")
    keys = [f"reports/{data['day']}.html"]
    if latest:
        keys.extend(["reports/latest.html", "latest.html"])
    for key in keys:
        client.put_object(Bucket="serving", Key=key, Body=html,
                          ContentType="text/html; charset=utf-8")
        print(f"Wrote s3://serving/{key}")
