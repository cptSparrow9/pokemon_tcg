#!/usr/bin/env python3
"""Refresh data.json with the top chase cards of every Mega-era set.

    python3 update_prices.py                 # daily update
    python3 update_prices.py --backfill 12   # also fill in up to 12 past weeks

Prices are TCGplayer market prices, read through the free TCGCSV mirror. The
exchange rate is the Bank of Canada daily rate. Uses only the standard library.

TCGCSV rebuilds once a day and asks clients not to poll it or to download a price
archive twice, so both cases are skipped when we already have the data.
"""
import argparse
import json
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
DATA_FILE = ROOT / "data.json"
HISTORY_FILE = ROOT / "history.json"
USER_AGENT = "tcg-chase-tracker/1.0"
BASE = "https://tcgcsv.com/tcgplayer/3"
ARCHIVE = "https://tcgcsv.com/archive/tcgplayer/prices-{}.ppmd.7z"
FX_URL = "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?recent=1"

TOP_N = 5
# Keep prices for more cards than we show, so a newcomer to the top 5 has history.
KEEP_PER_SET = 30

# Release order. "groups" are TCGplayer group ids; 30th Celebration is split in two there.
SETS = [
    {"slug": "mega-evolution", "name": "Mega Evolution", "groups": [24380], "release": "2025-09-26"},
    {"slug": "phantasmal-flames", "name": "Phantasmal Flames", "groups": [24448], "release": "2025-11-14"},
    {"slug": "ascended-heroes", "name": "Ascended Heroes", "groups": [24541], "release": "2026-01-30"},
    {"slug": "perfect-order", "name": "Perfect Order", "groups": [24587], "release": "2026-03-27"},
    {"slug": "chaos-rising", "name": "Chaos Rising", "groups": [24655], "release": "2026-05-22"},
    {"slug": "pitch-black", "name": "Pitch Black", "groups": [24688], "release": "2026-07-17"},
    {"slug": "30th-celebration", "name": "30th Celebration", "groups": [24722, 24837], "release": "2026-09-16"},
    {"slug": "delta-reign", "name": "Delta Reign", "groups": [24831], "release": "2026-11-06"},
    {"slug": "flowing-fists", "name": "Flowing Fists", "groups": [24955], "release": "2027-02-06"},
]


class RateLimited(Exception):
    pass


def get(url, timeout=60):
    time.sleep(0.15)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def results(url):
    payload = json.loads(get(url))
    if not payload.get("success"):
        raise RuntimeError(f"{url} reported errors: {payload.get('errors')}")
    return payload["results"]


def load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, value, **options):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, **options) + "\n")
    temporary.replace(path)


def market_prices(rows):
    """Product id -> market price, taking the dearest printing when there are several."""
    prices = {}
    for row in rows:
        if row["marketPrice"]:
            key = str(row["productId"])
            prices[key] = max(prices.get(key, 0), row["marketPrice"])
    return prices


def top(prices, count):
    return dict(sorted(prices.items(), key=lambda item: -item[1])[:count])


def singles(products):
    """Only single cards have a collector number; boosters and boxes do not."""
    cards = {}
    for product in products:
        extra = {item["name"]: item["value"] for item in product["extendedData"]}
        if "Number" not in extra:
            continue
        number = extra["Number"]
        cards[str(product["productId"])] = {
            "id": product["productId"],
            "name": re.sub(rf"\s*-\s*{re.escape(number)}", "", product["name"]).strip(),
            "number": number,
            "rarity": extra.get("Rarity", ""),
            "image": f"https://tcgplayer-cdn.tcgplayer.com/product/{product['productId']}_in_1000x1000.jpg",
            "url": product["url"],
        }
    return cards


# Name in data.json -> how TCGplayer names that Elite Trainer Box after the set name.
BOX_KINDS = {"box": r"Elite Trainer Box( \[.+\])?",
             "centerBox": r"Pokemon Center Elite Trainer Box( \(Exclusive\))?( \[.+\])?"}


def trainer_boxes(products, set_name, kind):
    """One kind of Elite Trainer Box, once per design; not cases or code cards."""
    pattern = re.compile(rf"{re.escape(set_name)} {BOX_KINDS[kind]}")
    return {str(p["productId"]): {
        "id": p["productId"], "name": p["name"], "url": p["url"],
        "image": f"https://tcgplayer-cdn.tcgplayer.com/product/{p['productId']}_in_1000x1000.jpg",
    } for p in products if pattern.fullmatch(p["name"])}


def exchange_rate(previous):
    try:
        row = json.loads(get(FX_URL))["observations"][-1]
        return {"usdToCad": float(row["FXUSDCAD"]["v"]), "date": row["d"], "source": "Bank of Canada"}
    except Exception as error:
        if not previous:
            raise
        print(f"Exchange rate unavailable ({error}); keeping the one from {previous['date']}")
        return previous


def archived_prices(day):
    """Per-set prices for one past day, or None if there is no archive for it."""
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "prices.7z"
        try:
            archive.write_bytes(get(ARCHIVE.format(day), timeout=180))
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise RateLimited from error
            print(f"  {day}: no archive ({error.code})")
            return None
        # bsdtar ships with macOS and reads 7z.
        names = subprocess.run(["bsdtar", "-tf", archive], check=True, capture_output=True, text=True).stdout.split("\n")
        found = {}
        for group in (group for item in SETS for group in item["groups"]):
            name = f"{day}/3/{group}/prices"
            if name in names:
                found[group] = name
        if not found:
            return {}
        subprocess.run(["bsdtar", "-xf", archive, "-C", folder, *found.values()], check=True)
        return {group: market_prices(json.loads((Path(folder) / name).read_text())["results"])
                for group, name in found.items()}


def backfill(history, card_ids, today, weeks):
    for week in range(1, weeks + 1):
        day = (today - timedelta(weeks=week)).isoformat()
        if day in history:
            continue
        try:
            by_group = archived_prices(day)
        except RateLimited:
            print(f"  {day}: TCGCSV asked us to slow down; run --backfill again later for older weeks")
            return
        if by_group is None:
            continue
        snapshot = {}
        for item in SETS:
            # Prices before release are presale noise.
            if day < item["release"]:
                continue
            prices = {}
            for group in item["groups"]:
                prices.update({k: v for k, v in by_group.get(group, {}).items() if k in card_ids})
            snapshot.update(top(prices, KEEP_PER_SET))
        history[day] = snapshot
        save(HISTORY_FILE, history, sort_keys=True, separators=(",", ":"))
        print(f"  {day}: {len(snapshot)} card prices")


def weekly_change(points, today):
    """Change against the snapshot closest to 7 days ago; None when there isn't one within 5-9 days."""
    candidates = [(abs((today - date.fromisoformat(day)).days - 7), price) for day, price in points
                  if 5 <= (today - date.fromisoformat(day)).days <= 9]
    if not candidates:
        return None
    previous = min(candidates)[1]
    current = points[-1][1]
    return {"usd": round(current - previous, 2), "percent": round((current - previous) / previous * 100, 1)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--backfill", type=int, default=0, metavar="WEEKS",
                        help="download missing weekly snapshots from the TCGCSV archive (about 4 MB each)")
    parser.add_argument("--force", action="store_true", help="refresh even if TCGCSV has nothing new")
    options = parser.parse_args()

    old = load(DATA_FILE, {})
    history = load(HISTORY_FILE, {})
    updated = get("https://tcgcsv.com/last-updated.txt").decode().strip()
    if old.get("pricesUpdated") == updated and not options.backfill and not options.force:
        print(f"Already up to date ({updated}).")
        return
    today = date.fromisoformat(updated[:10])

    catalog, current, boxes = {}, {}, {}
    for item in SETS:
        cards, prices, found = {}, {}, {kind: {} for kind in BOX_KINDS}
        for group in item["groups"]:
            products = results(f"{BASE}/{group}/products")
            cards.update(singles(products))
            for kind in BOX_KINDS:
                found[kind].update(trainer_boxes(products, item["name"], kind))
            prices.update(market_prices(results(f"{BASE}/{group}/prices")))
        catalog[item["slug"]] = cards
        # When a set has two designs, follow the cheaper one.
        boxes[item["slug"]] = {kind: min(((prices[key], key, box[key]) for key in box if key in prices), default=None)
                               for kind, box in found.items()}
        current[item["slug"]] = {k: v for k, v in prices.items() if k in cards}
        # A new set may take a few days to get prices, but one that had them should not lose them.
        had_cards = any(entry["slug"] == item["slug"] and entry["cards"] for entry in old.get("sets", []))
        if had_cards and not current[item["slug"]]:
            raise RuntimeError(f"{item['name']} lost all its prices; data.json left unchanged")

    history[today.isoformat()] = {k: v for item in SETS if item["release"] <= today.isoformat()
                                  for k, v in top(current[item["slug"]], KEEP_PER_SET).items()}
    history[today.isoformat()].update({entry[1]: entry[0] for kinds in boxes.values() for entry in kinds.values() if entry})
    if options.backfill:
        print("Backfilling weekly history")
        backfill(history, {k for cards in catalog.values() for k in cards}, today, options.backfill)

    def tracked(key, details, price):
        points = [[day, history[day][key]] for day in sorted(history) if key in history[day]]
        return {**details, "usd": price, "week": weekly_change(points, today), "history": points}

    sets = []
    for item in SETS:
        released = item["release"] <= today.isoformat()
        cards = [tracked(key, catalog[item["slug"]][key], price)
                 for key, price in (top(current[item["slug"]], TOP_N).items() if released else [])]
        tracked_boxes = {kind: entry and tracked(entry[1], entry[2], entry[0])
                         for kind, entry in boxes[item["slug"]].items()}
        sets.append({"slug": item["slug"], "name": item["name"], "release": item["release"],
                     "released": released, "cards": cards, **tracked_boxes})

    save(HISTORY_FILE, history, sort_keys=True, separators=(",", ":"))
    save(DATA_FILE, {"pricesUpdated": updated, "priceSource": "TCGplayer market price via TCGCSV",
                     "fx": exchange_rate(old.get("fx")), "sets": sets}, indent=1)

    for item in sets:
        print(f"\n{item['name']}" + ("" if item["released"] else f" (releases {item['release']})"))
        for card in item["cards"]:
            week = f"{card['week']['percent']:+.1f}%" if card["week"] else "n/a"
            print(f"  ${card['usd']:>8,.2f}  {week:>7}  {card['name']} {card['number']} ({card['rarity']})")
        for box in filter(None, (item[kind] for kind in BOX_KINDS)):
            week = f"{box['week']['percent']:+.1f}%" if box["week"] else "n/a"
            print(f"  ${box['usd']:>8,.2f}  {week:>7}  {box['name']}")


if __name__ == "__main__":
    main()
