"""Pick ~30 markets to track. Run once (or when you want to refresh the list).

Filters: reward > 0, ends in >= 10 days, tight book, mid 0.15-0.85,
min size affordable with CAPITAL. Ranks by snapshot reward share estimate,
then caps markets per event so one news story can't dominate the sample.
"""
import json, sys, datetime as dt
from common import reward_markets, books, rate, top

CAPITAL = 100.0
N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
now = dt.datetime.now(dt.timezone.utc)
cutoff = (now + dt.timedelta(days=10)).strftime("%Y-%m-%d")

ms = [m for m in reward_markets() if rate(m) > 0 and (m.get("end_date") or "") >= cutoff]
ms = [m for m in ms if m["rewards_min_size"] * 0.85 <= CAPITAL]
ms.sort(key=rate, reverse=True)
ms = ms[:600]
bk = {b["asset_id"]: b for b in books([m["tokens"][0]["token_id"] for m in ms])}

cands = []
for m in ms:
    b = bk.get(m["tokens"][0]["token_id"])
    t = top(b) if b else None
    if not t:
        continue
    bb, ba = t
    mid = (bb + ba) / 2
    if ba - bb > 0.04 or not 0.15 <= mid <= 0.85:
        continue
    v, mn = m["rewards_max_spread"] / 100, m["rewards_min_size"]

    def sc(levels):
        return sum(((v - abs(float(x["price"]) - mid)) / v) ** 2 * float(x["size"])
                   for x in levels if abs(float(x["price"]) - mid) < v and float(x["size"]) >= mn)

    qb, qa = sc(b["bids"]), sc(b["asks"])
    others = max(min(qb, qa), max(qb, qa) / 3)
    s = 0.01
    ours = ((v - s) / v) ** 2 * CAPITAL / (1 - 2 * s)  # two-sided
    est = rate(m) * ours / (ours + others)
    cands.append((est, m, mid))

cands.sort(key=lambda x: -x[0])
per_event, picked = {}, []
for est, m, mid in cands:
    e = m.get("event_id")
    if per_event.get(e, 0) >= 2:
        continue
    per_event[e] = per_event.get(e, 0) + 1
    picked.append({
        "condition_id": m["condition_id"], "question": m["question"],
        "event_id": e, "end_date": m.get("end_date"),
        "yes_token": m["tokens"][0]["token_id"], "no_token": m["tokens"][1]["token_id"],
        "rate_per_day": rate(m), "min_size": m["rewards_min_size"],
        "max_spread_c": m["rewards_max_spread"], "mid_at_pick": round(mid, 4),
        "snapshot_est_usd_day": round(est, 3),
    })
    if len(picked) >= N:
        break

json.dump({"picked_at": now.isoformat(), "capital": CAPITAL, "markets": picked},
          open("data/markets.json", "w"), indent=1)
print(f"picked {len(picked)} of {len(cands)} candidates")
