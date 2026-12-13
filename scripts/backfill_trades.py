"""Download taker trades for tracked markets over the logged period -> data/trades/<cid>.json"""
import json, os, glob, time
from common import S

ms = json.load(open("data/markets.json"))["markets"]
ts = [json.loads(l)["t"] for f in sorted(glob.glob("data/books/*.jsonl")) for l in open(f)]
start, end = min(ts), max(ts)
os.makedirs("data/trades", exist_ok=True)
for m in ms:
    out, cur = [], None
    for _ in range(50):
        prm = dict(condition=m["condition_id"], start=start, end=end, limit=500)
        if cur: prm["cursor"] = cur
        r = S.get("https://data-api.polymarket.com/v2/trades", timeout=30, params=prm)
        if r.status_code != 200:
            print("err", r.status_code, r.text[:150]); break
        d = r.json(); out += d["data"]
        pg = d.get("pagination", {})
        if not pg.get("has_more"): break
        cur = pg["next_cursor"]; time.sleep(0.3)
    keep = [{k: x[k] for k in ("side", "token_id", "size", "price", "timestamp", "outcome")} for x in out]
    json.dump(keep, open(f"data/trades/{m['condition_id']}.json", "w"))
    print(len(keep), m["question"][:50])
