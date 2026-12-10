"""Append one order-book snapshot of tracked markets to data/books/YYYY-MM-DD.jsonl.

Keeps only levels within max_spread + 3c of mid (enough to score rewards and
simulate our quotes) to keep the repo small. Also records reward params once a day.
Trades are NOT logged here: analyze.py backfills them from data-api by time range.
"""
import json, os, datetime as dt
from common import books, get, CLOB, rate, top

cfg = json.load(open("data/markets.json"))
ms = cfg["markets"]
now = dt.datetime.now(dt.timezone.utc)
day = now.strftime("%Y-%m-%d")
os.makedirs("data/books", exist_ok=True)

bk = {b["asset_id"]: b for b in books([m["yes_token"] for m in ms])}
rows = []
for m in ms:
    b = bk.get(m["yes_token"])
    t = top(b) if b else None
    if not t:
        rows.append({"c": m["condition_id"], "empty": 1})
        continue
    mid = sum(t) / 2
    w = m["max_spread_c"] / 100 + 0.03
    keep = lambda L: [[float(x["price"]), float(x["size"])] for x in L if abs(float(x["price"]) - mid) <= w]
    rows.append({"c": m["condition_id"], "bid": t[0], "ask": t[1],
                 "b": keep(b["bids"]), "a": keep(b["asks"]), "bt": b.get("timestamp")})
with open(f"data/books/{day}.jsonl", "a") as f:
    f.write(json.dumps({"t": int(now.timestamp()), "m": rows}, separators=(",", ":")) + "\n")

rp = f"data/rewards/{day}.json"
if not os.path.exists(rp):
    os.makedirs("data/rewards", exist_ok=True)
    cur = {}
    for m in ms:
        try:
            d = get(f"{CLOB}/rewards/markets/{m['condition_id']}")["data"]
            x = d[0] if d else {}
            cur[m["condition_id"]] = {"rate": rate(x), "min_size": x.get("rewards_min_size"),
                                      "max_spread_c": x.get("rewards_max_spread")}
        except Exception as e:
            cur[m["condition_id"]] = {"error": str(e)[:200]}
    json.dump(cur, open(rp, "w"))
print(f"logged {len(rows)} markets at {now.isoformat()}")
