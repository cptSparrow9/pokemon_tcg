#!/usr/bin/env python3
"""Decide what to post today and publish it to Instagram.

    python3 autopost.py check      # which account the token belongs to; posts nothing
    python3 autopost.py plan       # what is due today
    python3 autopost.py publish NAME KIND MEDIA_URL
    python3 autopost.py record NAME KIND STATUS

The token is read from IG_ACCESS_TOKEN (environment or .env) and is never printed.
Uses only the standard library.
"""
import argparse
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
POSTED_FILE = ROOT / "posted.json"
API = "https://graph.facebook.com/v27.0"

# Friday Reels start in this order; after that, whichever ran longest ago goes next.
REEL_ORDER = ["mega-era", "30th-celebration", "ascended-heroes", "phantasmal-flames"]
FIRST_GUESS = 662184  # Mega Charizard X ex: famous, and not in the first Mega era Reel
GUESS_MIN_USD = 40
POSTING_HOURS = range(16, 23)  # Toronto time; GitHub can start a scheduled run hours late
# One-time Reels: posted on this date, or on the next day with nothing else due if that run is missed.
EXTRAS = {"versus-ascended-heroes": "2027-01-02", "upcoming-flowing-fists": "2027-01-09"}
BOX_REELS = {"etb": "box", "etb-center": "centerBox"}  # they take turns; the values are keys in data.json
BOX_GAP_DAYS = 14  # skip the monthly box Reel if one went out this recently
MAX_PRICE_AGE_DAYS = 2
MAX_WEEKLY_CHANGE = 40  # percent; a bigger move is held for a person to look at


class InstagramError(RuntimeError):
    pass


def load(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def token():
    value = os.environ.get("IG_ACCESS_TOKEN")
    if not value and (ROOT / ".env").exists():
        match = re.search(r"^\s*IG_ACCESS_TOKEN\s*=\s*[\"']?([^\"'\s]+)", (ROOT / ".env").read_text(), re.M)
        value = match and match[1]
    if not value:
        raise InstagramError("IG_ACCESS_TOKEN is not set (GitHub secret, or .env on your Mac)")
    return value


def call(method, path, **params):
    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(
        f"{API}/{path}" + (f"?{query}" if method == "GET" and query else ""),
        data=query.encode() if method == "POST" else None,
        headers={"Authorization": f"Bearer {token()}"}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            message = json.load(error)["error"]["message"]
        except (ValueError, KeyError):
            message = "no details"
        raise InstagramError(f"Instagram said {error.code}: {message}") from None


def account():
    found = call("GET", "me/assigned_instagram_accounts", fields="id,username").get("data", [])
    if len(found) != 1:
        raise InstagramError(f"Expected one Instagram account on this token, found {[a['username'] for a in found]}")
    return found[0]


def next_reel(data, posted):
    names = ["mega-era"] + [item["slug"] for item in data["sets"] if item["cards"]]

    def turn(name):
        last = max((e["date"] for e in posted if e["name"] == name and e["kind"] == "reel"), default="")
        return last, REEL_ORDER.index(name) if name in REEL_ORDER else len(REEL_ORDER)

    return min(names, key=turn)


def next_guess(data, posted):
    """The card asked about longest ago, from the set used longest ago, dearest first."""
    cards = [(card, item["slug"]) for item in data["sets"] for card in item["cards"] if card["usd"] >= GUESS_MIN_USD]
    asked = {entry["name"]: entry["date"] for entry in posted if entry["name"].startswith("guess-")}
    set_asked = {}
    for card, slug in cards:
        set_asked[slug] = max(set_asked.get(slug, ""), asked.get(f"guess-{card['id']}", ""))

    def turn(entry):
        card, slug = entry
        return (asked.get(f"guess-{card['id']}", ""), card["id"] != FIRST_GUESS, set_asked[slug], -card["usd"])

    return f"guess-{min(cards, key=turn)[0]['id']}"


def next_extra(posted, today):
    done = {entry["name"] for entry in posted}
    return next((name for name, day in EXTRAS.items() if day <= today.isoformat() and name not in done), None)


def next_boxes(posted):
    """The box ranking that was published longest ago."""
    return min(BOX_REELS, key=lambda name: max(
        (e["date"] for e in posted if e["name"] == name and e.get("status") != "draft"), default=""))


def boxes_due(posted, today):
    """First Friday of the month, unless a box ranking was published recently."""
    since = (today - timedelta(days=BOX_GAP_DAYS)).isoformat()
    recent = any(e["name"] in BOX_REELS and e.get("status") != "draft" and e["date"] > since for e in posted)
    return today.weekday() == 4 and today.day <= 7 and not recent


def plan(data, posted, today, name="auto", force=False, hour=None):
    """Return (name, kind, hold). name is None when nothing is due; hold is why a person should check it."""
    manual = name != "auto"
    if hour is not None and hour not in POSTING_HOURS and not force and not manual:
        return None, None, None
    if any(entry["date"] == today.isoformat() for entry in posted) and not force and not manual:
        return None, None, None
    kind = "reel"
    if not manual:
        if today.weekday() == 0:
            name = "movers"
        elif today.weekday() == 2:
            name = next_guess(data, posted)
        elif boxes_due(posted, today):
            name = next_boxes(posted)
        elif today.weekday() == 4 or force:
            name = next_reel(data, posted)
        else:
            name = next_extra(posted, today)
            if not name:
                return None, None, None
    elif name == "guess":
        name = next_guess(data, posted)

    hold = None
    age = (today - datetime.fromisoformat(data["pricesUpdated"][:10]).date()).days
    if age > MAX_PRICE_AGE_DAYS:
        hold = f"prices are {age} days old"
    cards = [card for item in data["sets"] if name in (item["slug"], "movers", "mega-era") for card in item["cards"]]
    cards += [card for item in data["sets"] for card in item["cards"] if name == f"guess-{card['id']}"]
    if name in BOX_REELS:
        cards = [item[BOX_REELS[name]] for item in data["sets"]
                 if item["released"] and item.get(BOX_REELS[name])]
    if name.startswith("versus-"):
        cards = [item[key] for item in data["sets"] if name == f"versus-{item['slug']}"
                 for key in BOX_REELS.values() if item.get(key)]
    for card in cards:
        if card["week"] and abs(card["week"]["percent"]) > MAX_WEEKLY_CHANGE:
            hold = f"{card['name']} {card.get('number', '')} moved {card['week']['percent']:+.1f}% in a week"
    return name, kind, hold


def wait_until(check, tries, seconds, problem):
    for attempt in range(tries):
        if check():
            return
        time.sleep(seconds)
    raise InstagramError(problem)


def reachable(url, kind):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=20) as response:
            return response.headers.get("content-type", "").startswith(kind)
    except urllib.error.URLError:
        return False


def publish(kind, url, caption):
    media_type = "image/" if kind == "image" else "video/"
    wait_until(lambda: reachable(url, media_type), 30, 10, f"{url} is not publicly reachable as {media_type}")
    user = account()["id"]

    # A rerun after a crash must not post twice. Stories have no caption to compare.
    for item in [] if kind == "story" else call("GET", f"{user}/media", fields="caption,media_product_type", limit=10).get("data", []):
        same_kind = (item.get("media_product_type") == "REELS") == (kind == "reel")
        if same_kind and (item.get("caption") or "").strip() == caption.strip():
            print("Already on Instagram; not posting it again")
            return item["id"]

    media = {"image": {"image_url": url, "caption": caption},
             "reel": {"media_type": "REELS", "video_url": url, "share_to_feed": "true", "caption": caption},
             "story": {"media_type": "STORIES", "video_url": url}}[kind]
    container = call("POST", f"{user}/media", **media)["id"]

    def finished():
        try:
            status = call("GET", container, fields="status_code").get("status_code")
        except OSError as error:  # a timeout or dropped connection: just ask again
            print(f"No answer from Instagram ({error}); checking again")
            return False
        if status in ("ERROR", "EXPIRED"):
            raise InstagramError(f"Instagram could not process the {kind} ({status})")
        return status == "FINISHED"

    wait_until(finished, 60, 10, f"Instagram took too long to process the {kind}")
    return call("POST", f"{user}/media_publish", creation_id=container)["id"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    planner = commands.add_parser("plan")
    planner.add_argument("--name", default="auto")
    planner.add_argument("--force", action="store_true")
    publisher = commands.add_parser("publish")
    recorder = commands.add_parser("record")
    for command in (publisher, recorder):
        command.add_argument("name")
        command.add_argument("kind", choices=["image", "reel", "story"])
    publisher.add_argument("url")
    recorder.add_argument("status")
    options = parser.parse_args()

    now = datetime.now(ZoneInfo("America/Toronto"))
    today = now.date()
    posted = load(POSTED_FILE, [])
    if options.command == "check":
        print(f"Connected to @{account()['username']}")
    elif options.command == "plan":
        name, kind, hold = plan(load(ROOT / "data.json"), posted, today, options.name, options.force, now.hour)
        print(f"name={name or ''}\nkind={kind or ''}\nhold={hold or ''}")
    elif options.command == "publish":
        caption = (ROOT / "out" / options.name / "caption.txt").read_text()
        print(f"Published: {publish(options.kind, options.url, caption)}")
    else:
        posted.append({"date": today.isoformat(), "name": options.name, "kind": options.kind,
                       "status": options.status})
        POSTED_FILE.write_text(json.dumps(posted, indent=1) + "\n")


if __name__ == "__main__":
    try:
        main()
    except InstagramError as error:
        raise SystemExit(f"error: {error}")
