"""Fake-money trading bot. No broker, no keys. Run once a day after the market closes."""
import datetime as dt, json, os, urllib.request
from zoneinfo import ZoneInfo

SYMBOL, FAST, SLOW = "SPY", 20, 50
START_CASH, POSITION, STOP_LOSS, FEE = 1000.0, 0.25, 0.08, 0.001

def get_days():
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?range=1y&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    now = dt.datetime.now(ZoneInfo("America/New_York"))
    days = []
    for t, o, c in zip(res["timestamp"], q["open"], q["close"]):
        d = dt.datetime.fromtimestamp(t, ZoneInfo("America/New_York")).date()
        if o and c and (d < now.date() or now.hour >= 17):   # finished days only
            days.append((d.isoformat(), o, c))
    return days

def step(s, days):
    date, open_, close = days[-1]
    if date == s["last_date"]:
        return False                       # no new trading day
    if s["pending"] == "BUY":              # fill at the open after the signal
        spend = s["cash"] * POSITION
        s["shares"], s["entry"] = spend * (1 - FEE) / open_, open_
        s["cash"] -= spend
        s["history"].append(f"{date} BUY ${spend:,.2f} at ${open_:,.2f}")
    elif s["pending"] == "SELL":
        s["history"].append(f"{date} SELL {s['shares']:.4f} shares at ${open_:,.2f}")
        s["cash"] += s["shares"] * open_ * (1 - FEE)
        s["shares"] = 0.0
    closes = [d[2] for d in days]
    up = sum(closes[-FAST:]) / FAST > sum(closes[-SLOW:]) / SLOW
    s["pending"] = None
    if s["shares"] and (not up or close < s["entry"] * (1 - STOP_LOSS)):
        s["pending"] = "SELL"
    elif not s["shares"] and up:
        s["pending"] = "BUY"
    s["last_date"], s["price"] = date, close
    return True

def report(s):
    value = s["cash"] + s["shares"] * s["price"]
    lines = ["# My fake-money bot", "",
        f"**Account value:** ${value:,.2f} (started with ${START_CASH:,.0f})", "",
        f"- Cash: ${s['cash']:,.2f}",
        f"- Holding: {s['shares']:.4f} shares of {SYMBOL}",
        f"- Last price: ${s['price']:,.2f} on {s['last_date']}",
        f"- Next trading day: {s['pending'] or 'no trade'}", "", "## Trades", ""]
    lines += [f"- {h}" for h in reversed(s["history"])] or ["No trades yet."]
    return "\n".join(lines) + "\n"

def main():
    s = {"cash": START_CASH, "shares": 0.0, "entry": 0.0, "pending": None,
         "last_date": "", "price": 0.0, "history": []}
    if os.path.exists("account.json"):
        with open("account.json") as f:
            s = json.load(f)
    days = get_days()
    if len(days) < SLOW:
        raise SystemExit("Not enough price data")
    step(s, days)
    with open("account.json", "w") as f:
        json.dump(s, f, indent=1)
    with open("README.md", "w") as f:
        f.write(report(s))
    print(report(s))

if __name__ == "__main__":
    main()
