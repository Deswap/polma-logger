# polma-logger

Read-only logger to test whether Polymarket **liquidity rewards** are worth it with ~$100.
No keys, no orders. Uses public endpoints only.

- `scripts/select_markets.py` picks ~30 reward markets (tight book, mid 0.15–0.85, ends ≥10 days out, ≤2 per event).
- `scripts/log_books.py` (every 10 min via GitHub Actions) appends a trimmed order-book snapshot to `data/books/YYYY-MM-DD.jsonl` and daily reward params to `data/rewards/`.
- Analysis (after 5–7 days): simulate a two-sided quote 1–2¢ from mid, count fills from backfilled trades (`data-api.polymarket.com/trades`), net PnL = estimated reward − mark-to-market loss.

Cost: ~144 runs/day ≈ 1,000 Actions minutes/week (private repo free tier: 2,000/month).
