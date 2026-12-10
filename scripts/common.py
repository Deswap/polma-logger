"""Shared helpers. Read-only public Polymarket endpoints, no credentials."""
import json, time, requests

CLOB = "https://clob.polymarket.com"
S = requests.Session()


def get(url, **kw):
    for i in range(4):
        r = S.get(url, timeout=30, **kw)
        if r.status_code == 200:
            return r.json()
        time.sleep(2 * (i + 1))
    r.raise_for_status()


def reward_markets(max_pages=100):
    out, cur = [], ""
    for _ in range(max_pages):
        u = f"{CLOB}/rewards/markets/multi?order_by=rate_per_day&position=DESC&page_size=100"
        if cur:
            u += f"&next_cursor={cur}"
        d = get(u)
        out += d["data"]
        cur = d.get("next_cursor")
        if not cur or cur == "LTE=" or not d["data"]:
            break
    return out


def books(token_ids):
    res = []
    for i in range(0, len(token_ids), 100):
        body = [{"token_id": t} for t in token_ids[i:i + 100]]
        for k in range(4):
            r = S.post(f"{CLOB}/books", json=body, timeout=30)
            if r.status_code == 200:
                res += r.json()
                break
            time.sleep(2 * (k + 1))
        else:
            r.raise_for_status()
    return res


def rate(m):
    return sum(c.get("rate_per_day", 0) for c in m.get("rewards_config") or [])


def top(book):
    bids = [float(x["price"]) for x in book.get("bids", [])]
    asks = [float(x["price"]) for x in book.get("asks", [])]
    if not bids or not asks:
        return None
    return max(bids), min(asks)
