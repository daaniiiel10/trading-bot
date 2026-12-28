"""Fake-money trading bot v2. No broker, no real orders. Run once a day after the close."""
import datetime as dt, json, os, urllib.request
from zoneinfo import ZoneInfo

SYMBOL, FAST, SLOW = "SPY", 20, 50
START_CASH = 1000.0
RISK, STOP_LOSS = 0.0025, 0.08   # lose about 0.25% of the account if the stop fills at its price
MAX_POSITION = 0.25
COST = 0.001                     # spread, slippage and fees, per side
MAX_DRAWDOWN = 0.10              # no new buys after a 10% fall from the peak
NY = ZoneInfo("America/New_York")

def get_days():
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=10y&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    now = dt.datetime.now(NY)
    days = []
    for t, o, l, c in zip(res["timestamp"], q["open"], q["low"], q["close"]):
        d = dt.datetime.fromtimestamp(t, NY).date()
        if o and l and c and l <= min(o, c) * 1.001 and (d < now.date() or now.hour >= 17):
            days.append((d.isoformat(), o, l, c))
    return days

def new_account():
    return {"cash": START_CASH, "shares": 0.0, "entry": 0.0, "pending": None,
            "last_date": "", "price": 0.0, "history": []}

def sell(s, date, price, why):
    got = s["shares"] * price * (1 - COST)
    s["closed"].append(got - s["shares"] * s["entry"] / (1 - COST))
    s["history"].append(f"{date} SELL at ${price:,.2f} ({why})")
    s["cash"] += got
    s["shares"] = 0.0

def step(s, window, stop_file=False):
    """Process one finished day. window = price days ending with that day."""
    for key, val in (("peak", START_CASH), ("worst", 0.0), ("closed", []), ("halted", False)):
        s.setdefault(key, val)
    date, open_, low, close = window[-1]
    if s["pending"] == "BUY" and not stop_file and not s["halted"]:
        value = s["cash"]
        spend = min(value * RISK / STOP_LOSS, value * MAX_POSITION)
        s["shares"], s["entry"] = spend * (1 - COST) / open_, open_
        s["cash"] -= spend
        s["history"].append(f"{date} BUY ${spend:,.2f} at ${open_:,.2f}")
    elif s["pending"] == "SELL" and s["shares"]:
        sell(s, date, open_, "trend ended")
    stop = s["entry"] * (1 - STOP_LOSS)
    if s["shares"] and low <= stop:
        sell(s, date, min(open_, stop), "stop loss")   # a gap down fills at the open
        stopped = True
    else:
        stopped = False
    value = s["cash"] + s["shares"] * close
    s["peak"] = max(s["peak"], value)
    fall = 1 - value / s["peak"]
    s["worst"] = max(s["worst"], fall)
    s["halted"] = s["halted"] or fall >= MAX_DRAWDOWN
    closes = [d[3] for d in window]
    up = sum(closes[-FAST:]) / FAST > sum(closes[-SLOW:]) / SLOW
    s["pending"] = None
    if s["shares"] and not up:
        s["pending"] = "SELL"
    elif not s["shares"] and up and not stopped and not stop_file and not s["halted"]:
        s["pending"] = "BUY"
    s["last_date"], s["price"] = date, close

def backtest(days):
    s = new_account()
    for i in range(SLOW - 1, len(days)):
        step(s, days[i - SLOW + 1:i + 1])
    value = s["cash"] + s["shares"] * s["price"]
    wins = [p for p in s["closed"] if p > 0]
    losses = [-p for p in s["closed"] if p <= 0]
    first, last = days[SLOW - 1][3], days[-1][3]
    n = len(s["closed"])
    return (f"| {days[SLOW - 1][0]} to {days[-1][0]} | {value / START_CASH - 1:+.1%} | {s['worst']:.1%} "
            f"| {last / first - 1:+.1%} | {n} | {len(wins) / n if n else 0:.0%} "
            f"| {sum(wins) / sum(losses) if sum(losses) else 0:.2f} | {'yes' if s['halted'] else 'no'} |")

def report(s, days):
    value = s["cash"] + s["shares"] * s["price"]
    cut = len(days) * 7 // 10
    lines = ["# My fake-money bot", "",
        f"**Account value:** ${value:,.2f} (started with ${START_CASH:,.0f})", "",
        f"- Cash: ${s['cash']:,.2f}",
        f"- Holding: {s['shares']:.4f} shares of {SYMBOL}",
        f"- Last price: ${s['price']:,.2f} on {s['last_date']}",
        f"- Next trading day: {s['pending'] or 'no trade'}",
        f"- Safety halt: {'ON' if s['halted'] else 'off'}", "", "## Trades", ""]
    lines += [f"- {h}" for h in reversed(s["history"])] or ["No trades yet."]
    lines += ["", "## Backtest (past data, not a promise)", "",
        "| Period | Bot | Worst drop | Buy and hold | Trades | Win rate | Profit factor | Halted |",
        "|---|---|---|---|---|---|---|---|",
        backtest(days[:cut]), backtest(days[cut - SLOW + 1:]), "",
        "Dividends are not counted. Buy and hold is 100% invested; the bot uses about 3% per trade."]
    return "\n".join(lines) + "\n"

def main():
    s = new_account()
    if os.path.exists("account.json"):
        with open("account.json") as f:
            s = json.load(f)
    days = get_days()
    if len(days) < 500:
        raise SystemExit("Not enough price data, nothing changed")
    stop_file = os.path.exists("STOP")
    new = [i for i, d in enumerate(days) if d[0] > s["last_date"]]
    if not s["last_date"]:
        new = new[-1:]                     # first run starts today
    for i in new:                          # also catches up on missed days
        step(s, days[i - SLOW + 1:i + 1], stop_file)
    if stop_file and s["pending"] == "BUY":
        s["pending"] = None
    for key, val in (("halted", False),):
        s.setdefault(key, val)
    text = report(s, days)
    with open("account.json", "w") as f:
        json.dump(s, f, indent=1)
    with open("README.md", "w") as f:
        f.write(text)
    print(text)

if __name__ == "__main__":
    main()
