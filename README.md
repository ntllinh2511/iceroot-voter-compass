# IceRoot Voter Compass (testnet)

A static page that shows, for every active IceRoot testnet validator, what it declared as a reward share, what it actually paid its voters, and what a vote there earns, measured on chain by the public indexer. Paste a voting address to check your own vote.

**Live page:** https://ntllinh2511.github.io/iceroot-voter-compass/

## Fairness rules

- **No ranking, no score, no recommendation.** The table follows the chain's rank order; readers sort by any column.
- **Same formula for every row.** Every figure is copied from the indexer or computed by a formula written on the page and in `fetch.py`.
- **Open data.** `site/data.json` holds every figure the page shows, with the block it was read at.
- **Disclosure.** Written by the operator of the validator `budfoxpro`. Its row gets no special treatment; corrections are welcome as issues.

## Where the numbers come from

| Figure | Source |
|---|---|
| Rank, seat, weight, voters, production, payouts | `/validator/snapshot` of the public indexer (the record the wallets' vote library reads) |
| Share in force and declared changes | `/validator/terms` |
| Paid (30 d) | `credited ÷ expected` over the closed intervals of the last 30 days |
| Measured / weight / day | `per_weight_ppb ÷ 10⁹` |
| Estimate / weight / day | `share × (forged in 30 d ÷ seated days) × block reward of the rank × 0.9 ÷ current weight` (`economics.md`: 1.8–2.2 ROOT by rank, 10% to the protocol funds; fees left out) |
| Your vote | `/search/votes` and the relay's `/account/balance`, read in your browser |

The indexer's self-funded vote share is kept in `data.json` but not shown, because it counts reward payouts as self-funding today (heartwood-core#322).

## Run it yourself

```bash
python3 fetch.py --out site/data.json      # Python 3.8+, standard library only; about 95 requests at 1 per second
cd site && python3 -m http.server 8000     # then open http://127.0.0.1:8000
```

`fetch.py --indexer http://127.0.0.1:17670/api --delay 0` reads your own indexer instead.

A GitHub Action (`.github/workflows/refresh.yml`) refreshes `site/data.json` every hour and publishes `site/` with GitHub Pages.

## Licence

MIT. Community tool, not affiliated with or endorsed by the IceRoot team.
