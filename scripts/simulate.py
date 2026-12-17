"""Simulate a two-sided reward-farming quote per market with $CAP, s cents from mid.

Per ~10-min snapshot: quote bid=floor(mid-s), ask=ceil(mid+s) (YES terms). Fill when a
taker trade in the interval prints at or through our price (we assume we fill first: pessimistic
for adverse selection). Reward = rate * dt/day * ours/(ours+others) using the snapshot book.
PnL = rewards + inventory mark-to-market at last mid. Prints per-market and per-day results.
"""
import json, glob, math, sys, collections
CAP = float(sys.argv[1]) if len(sys.argv) > 1 else 100
S_C = float(sys.argv[2]) if len(sys.argv) > 2 else 0.01
INV_CAP = float(sys.argv[3]) if len(sys.argv) > 3 else 1e9  # max |position| as fraction of N
PROFIT_STOP = float(sys.argv[4]) if len(sys.argv) > 4 else 1e9  # stop quoting for the day at +X% of CAP
LOSS_STOP = float(sys.argv[5]) if len(sys.argv) > 5 else 1e9    # at -Y% of CAP: pull quotes + close position (taker)
FEE_RATE = 0.05
ms = {m["condition_id"]: m for m in json.load(open("data/markets.json"))["markets"]}
import os
_ex = os.environ.get("SIM_EXCLUDE")
if _ex: ms = {k: v for k, v in ms.items() if k not in set(json.load(open(_ex)))}
rates = {}
for f in glob.glob("data/rewards/*.json"):
    rates[f.split("/")[-1][:10]] = json.load(open(f))
snaps = [json.loads(l) for f in sorted(glob.glob("data/books/*.jsonl")) for l in open(f)]
import os
START = int(os.environ.get("SIM_START", 1797011400)); END = int(os.environ.get("SIM_END", 4e9))
snaps = [s for s in snaps if START <= s["t"] <= END]  # from 2026-12-11 17:50Z (regular logging)
snaps.sort(key=lambda s: s["t"])
day_of = lambda t: __import__("datetime").datetime.fromtimestamp(t, __import__("datetime").timezone.utc).strftime("%Y-%m-%d")

res = {}
STOPS = {}
daily = collections.defaultdict(float)
for cid, m in ms.items():
    tr = json.load(open(f"data/trades/{cid}.json"))
    ev = []
    for x in tr:  # convert to YES terms: taker_side_yes, price_yes
        p, side = float(x["price"]), x["side"]
        if x["token_id"] != m["yes_token"]:
            p, side = 1 - p, ("SELL" if side == "BUY" else "BUY")
        ev.append((int(x["timestamp"]), side, p, float(x["size"])))
    ev.sort()
    cash, inv, rew, fills, last_mid, start_eq = CAP, 0.0, 0.0, 0, None, CAP
    v = m["max_spread_c"] / 100; mn = m["min_size"]
    ei = 0
    day_rew = collections.defaultdict(float)
    cur_day, day_start, halted, stops = None, CAP, False, 0
    for k in range(len(snaps) - 1):
        t0, t1 = snaps[k]["t"], snaps[k + 1]["t"]
        row = next((r for r in snaps[k]["m"] if r["c"] == cid), None)
        while ei < len(ev) and ev[ei][0] < t0: ei += 1
        if not row or row.get("empty"):
            continue
        mid = (row["bid"] + row["ask"]) / 2; last_mid = mid
        eq_now = cash + (inv * mid if inv > 0 else -inv * (1 - mid)) + rew
        d = day_of(t0)
        if d != cur_day:
            cur_day, day_start, halted = d, eq_now, False
        dp = (eq_now - day_start) / CAP * 100
        if not halted and dp >= PROFIT_STOP:
            halted = True; stops += 1
        if not halted and dp <= -LOSS_STOP:
            halted = True; stops += 1
            if inv > 0:   # sell YES at best bid
                px = row["bid"]; cash += inv * px - inv * FEE_RATE * px * (1 - px); inv = 0
            elif inv < 0: # sell NO = buy YES at ask, net: receive (1-ask) per NO share
                px = row["ask"]; q = -inv; cash += q * (1 - px) - q * FEE_RATE * px * (1 - px); inv = 0
        if halted:
            while ei < len(ev) and ev[ei][0] < t1: ei += 1
            continue
        B = math.floor((mid - S_C) * 100 + 1e-9) / 100
        A = math.ceil((mid + S_C) * 100 - 1e-9) / 100
        if B <= 0 or A >= 1: continue
        N = CAP / (B + 1 - A)
        # collateral-limited sizes
        alloc_b = max(cash, 0) * B / (B + 1 - A)
        bid_sz = min(N, alloc_b / B)
        ask_sz = min(N, max(inv, 0) + (max(cash, 0) - alloc_b) / (1 - A))
        if inv >= INV_CAP * N: bid_sz = 0
        if -inv >= INV_CAP * N: ask_sz = min(ask_sz, max(inv, 0))
        # reward score
        r = rates.get(day_of(t0), {}).get(cid, {})
        rate = r.get("rate", m["rate_per_day"]) or 0
        mn_d = r.get("min_size") or mn; v_d = (r.get("max_spread_c") or m["max_spread_c"]) / 100
        def sc(levels): return sum(((v_d - abs(p - mid)) / v_d) ** 2 * z for p, z in levels if abs(p - mid) < v_d and z >= mn_d)
        qb_o, qa_o = sc(row["b"]), sc(row["a"])
        others = max(min(qb_o, qa_o), max(qb_o, qa_o) / 3) if 0.1 <= mid <= 0.9 else min(qb_o, qa_o)
        f_b = ((v_d - (mid - B)) / v_d) ** 2 if mid - B < v_d else 0
        f_a = ((v_d - (A - mid)) / v_d) ** 2 if A - mid < v_d else 0
        ob = f_b * bid_sz if bid_sz >= mn_d else 0
        oa = f_a * ask_sz if ask_sz >= mn_d else 0
        ours = max(min(ob, oa), max(ob, oa) / 3) if 0.1 <= mid <= 0.9 else min(ob, oa)
        if ours > 0:
            got = rate * (t1 - t0) / 86400 * ours / (ours + others)
            rew += got; day_rew[day_of(t0)] += got
        # fills
        while ei < len(ev) and ev[ei][0] < t1:
            _, side, p, z = ev[ei]; ei += 1
            if side == "SELL" and p <= B and bid_sz > 0:      # taker sells YES into our bid
                q = min(z, bid_sz); bid_sz -= q; fills += 1
                cash -= q * B
                if inv < 0: k = min(q, -inv); cash += k  # merge YES+NO -> $1
                inv += q
            elif side == "BUY" and p >= A and ask_sz > 0:     # taker buys YES from our ask
                q = min(z, ask_sz); ask_sz -= q; fills += 1
                if inv > 0:
                    k = min(q, inv); cash += k * A; inv -= k; q -= k
                if q > 0:                                       # buy NO at 1-A
                    cash -= q * (1 - A); inv -= q
    if last_mid is None: continue
    eq = cash + (inv * last_mid if inv > 0 else -inv * (1 - last_mid))
    inv_pnl = eq - CAP
    res[cid] = (rew, inv_pnl, rew + inv_pnl, fills, inv, m["question"][:48])
    STOPS[cid] = stops
    for d, x in day_rew.items(): daily[d] += x

hours = (snaps[-1]["t"] - snaps[0]["t"]) / 3600
print(f"period {hours:.1f}h  snaps {len(snaps)}  CAP ${CAP} per market  s={S_C*100:.0f}c")
tot = [0, 0, 0]
for cid, (rw, ip, net, f, inv, q) in sorted(res.items(), key=lambda x: -x[1][2]):
    print(f"{net:8.2f}  rew {rw:7.2f}  inv {ip:8.2f}  fills {f:4d}  pos {inv:7.1f}  {q}")
    tot[0] += rw; tot[1] += ip; tot[2] += net
n = len(res)
print(f"TOTAL over {n} mkts: rew {tot[0]:.2f} inv {tot[1]:.2f} net {tot[2]:.2f}; per market per day net {tot[2]/n/(hours/24):.2f}")
pos = sum(1 for v in res.values() if v[2] > 0); print("markets net>0:", pos, "/", n)
w = sorted(v[2] for v in res.values()); print(f"worst3 {w[0]:.1f} {w[1]:.1f} {w[2]:.1f}  stops {sum(STOPS.values())}")
