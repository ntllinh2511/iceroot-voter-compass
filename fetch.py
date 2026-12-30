#!/usr/bin/env python3
"""Build site/data.json for IceRoot Voter Compass from the public testnet indexer.

Every figure is either copied from the indexer or computed by a formula written
in METHOD below and on the page. No validator is ranked, scored or favoured:
the page lists validators in the chain's own rank order and lets readers sort.
"""
import argparse, json, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone

NET = {"blockchain": "iceroot", "network": "testnet"}
BASE = 10 ** 18
# Block reward by seated rank (economics.md, reward.tiers) and the 10 % that goes to the
# two protocol funds (donations, 500 bp each). The producer keeps 90 % of the reward.
TIERS = [(10, 1.8), (21, 1.9), (32, 2.0), (43, 2.1), (53, 2.2)]
PRODUCER_SHARE = 0.9

def tier_reward(rank):
    for last, reward in TIERS:
        if rank <= last:
            return reward
    return None

class Api:
    def __init__(self, url, delay):
        self.url, self.delay, self.calls = url.rstrip("/"), delay, 0

    def post(self, route, body):
        data = json.dumps({"network_identifier": NET, **body}).encode()
        for attempt in range(5):
            time.sleep(self.delay)
            req = urllib.request.Request(self.url + route, data, {"content-type": "application/json",
                                                                  "user-agent": "voter-compass/0.1"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    self.calls += 1
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (429, 503) and attempt < 4:
                    time.sleep(3 * (attempt + 1))
                    continue
                raise SystemExit(f"{route}: HTTP {e.code} {e.read()[:300]!r}")
            except urllib.error.URLError as e:
                if attempt < 4:
                    time.sleep(3 * (attempt + 1))
                    continue
                raise SystemExit(f"{route}: {e}")

def root(s):
    return int(s) / BASE if s is not None else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--indexer", default="https://api-testnet.iceroot.com/indexer/api")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    ap.add_argument("--out", default="site/data.json")
    a = ap.parse_args()
    api = Api(a.indexer, a.delay)

    status = api.post("/indexer/status", {})
    vals, offset, stamp = [], 0, None
    while True:
        page = api.post("/validator/snapshot", {"limit": 100, "offset": offset})
        stamp = stamp or page["block_identifier"]
        vals += page["validators"]
        if page.get("next_offset") is None:
            break
        offset = page["next_offset"]
    seats = page["seats"]

    # Every active validator, plus any resigned one that still holds a seat (it keeps forging
    # until it is replaced), so the seat list is complete.
    active = [v for v in vals if v["status"] == "active" or v.get("seated")]
    ranked = sorted([v for v in active if v.get("rank") is not None], key=lambda v: v["rank"])
    line_weight = {}  # weight of the last seat and of the first rank outside it
    for v in ranked:
        if v["rank"] in (seats, seats + 1):
            line_weight[v["rank"]] = root(v["vote_weight"])

    out = []
    for v in active:
        t = api.post("/validator/terms", {"validator_identifier": {"name": v["name"]}})
        in_force = t.get("in_force")
        upcoming = [x for x in t.get("terms", []) if x["effective_from_ms"] > t["timestamp"]]
        upcoming = upcoming[-1] if upcoming else None
        w = root(v["vote_weight"]) or 0.0
        rank = v.get("rank")
        prod = v.get("production") or {}
        pay = v.get("payouts")
        seated_days = min(v.get("seated_seconds", 0) / 86400, 30)

        est_pool_day = est_per_weight = est_next_per_weight = None
        if v.get("seated") and rank and seated_days >= 0.5 and prod.get("forged"):
            est_pool_day = prod["forged"] / seated_days * tier_reward(rank) * PRODUCER_SHARE
            if in_force and w > 0:
                est_per_weight = est_pool_day * in_force["share_basis_points"] / 10000 / w
            if upcoming and w > 0:
                est_next_per_weight = est_pool_day * upcoming["share_basis_points"] / 10000 / w

        margin = None
        if rank and seats in line_weight and seats + 1 in line_weight:
            margin = w - line_weight[seats + 1] if rank <= seats else w - line_weight[seats]

        out.append({
            "name": v["name"], "address": v["address"], "status": v["status"], "rank": rank,
            "seated": v.get("seated", False),
            "weight": w, "voters": v.get("voters"),
            "seat_margin": margin,
            "seated_days_30": round(seated_days, 2),
            "forged_30": prod.get("forged"), "assigned_30": prod.get("assigned"),
            "self_funded_bp": v.get("self_funded_bp"),
            "declaration": v.get("declarations"),
            "terms_now": in_force and {"share_bp": in_force["share_basis_points"],
                                       "interval_days": in_force["interval_days"],
                                       "since_ms": in_force["effective_from_ms"]},
            "terms_next": upcoming and {"share_bp": upcoming["share_basis_points"],
                                        "interval_days": upcoming["interval_days"],
                                        "from_ms": upcoming["effective_from_ms"]},
            "terms_changes": t.get("total_count", 0),
            "paid_30": pay and {"intervals": pay["intervals"], "expected": root(pay["expected"]),
                                "credited": root(pay["credited"]),
                                "ratio": (int(pay["credited"]) / int(pay["expected"])) if int(pay["expected"]) else 1.0,
                                "per_weight_day": pay.get("per_weight_ppb") and pay["per_weight_ppb"] / 1e9},
            "est_pool_day": est_pool_day and round(est_pool_day, 3),
            "est_per_weight_day": est_per_weight,
            "est_next_per_weight_day": est_next_per_weight,
        })
    out.sort(key=lambda r: (r["rank"] is None, r["rank"] or 0, r["name"]))
    data = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "indexer": a.indexer, "release": status.get("release"),
        "block": stamp, "seats": seats,
        "registered": len(vals), "active": sum(v["status"] == "active" for v in vals),
        "validators": out, "requests": api.calls,
    }
    with open(a.out, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"{len(out)} validators listed, block {stamp['index']}, {api.calls} requests -> {a.out}", file=sys.stderr)

if __name__ == "__main__":
    main()
