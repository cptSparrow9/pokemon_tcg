#!/usr/bin/env python3
"""Turn data.json into Instagram posts, Reels and captions.

    python3 make_posts.py                          # every released set, plus weekly movers
    python3 make_posts.py ascended-heroes movers   # only these
    python3 make_posts.py --no-reel                # images and captions only

Each one lands in out/<name>/ as post.jpg (1080x1350), reel.mp4 (1080x1920) and caption.txt.
"""
import argparse
import json
import subprocess
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
OUT = ROOT / "out"
CACHE = ROOT / "cache"

BG, PANEL, LINE = "#0b0d14", "#171a25", "#343849"
TEXT, MUTED, GREEN, RED = "#f7f7f2", "#aeb3c4", "#7ef29a", "#ff7d8a"
FPS = 30
HANDLE = "@tcgpokemonindex"
MOVERS_MIN_USD = 20  # cheap cards swing by large percentages on small changes
RARITY = {"Special Illustration Rare": "SIR", "Mega Hyper Rare": "Mega Hyper", "Illustration Rare": "IR",
          "Classic Collection": "Classic", "RGB Rare": "RGB"}


@lru_cache(None)
def font(size, bold=True):
    return ImageFont.truetype(str(ROOT / f"assets/fonts/Montserrat-{'Bold' if bold else 'Medium'}.ttf"), size)


def write(draw, xy, text, size, fill=TEXT, bold=True, width=None, anchor="la"):
    """Draw text, shrinking it (and finally trimming it) to fit width."""
    while width and size > 17 and draw.textlength(text, font=font(size, bold)) > width:
        size -= 1
    if width and draw.textlength(text, font=font(size, bold)) > width:
        while draw.textlength(text + "…", font=font(size, bold)) > width:
            text = text[:-1]
        text = text.rstrip() + "…"
    draw.text(xy, text, font=font(size, bold), fill=fill, anchor=anchor)


@lru_cache(None)
def art(card_id, url, width):
    path = CACHE / f"{card_id}.jpg"
    if not path.exists():
        CACHE.mkdir(exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": "tcg-chase-tracker/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            path.write_bytes(response.read())
    height = round(width * 88 / 63)
    image = Image.open(path).convert("RGB").resize((width, height), Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("L", (width * 4, height * 4))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), round(width * 0.19), fill=255)
    image.putalpha(mask.resize((width, height), Image.Resampling.LANCZOS))
    return image


def place(canvas, card, xy, width):
    image = art(card["id"], card["image"], width)
    canvas.paste(image, xy, image)


def change(card):
    if not card["week"]:
        return "New this week", MUTED
    percent = card["week"]["percent"]
    if percent == 0:
        return "0.0% this week", MUTED
    return f"{'▲' if percent > 0 else '▼'} {abs(percent):.1f}% this week", GREEN if percent > 0 else RED


def write_change(draw, xy, card, size, width=None, center=False):
    """The arrow is drawn as a shape so it does not depend on the font having triangles."""
    text, color = change(card)
    if text[0] not in "▲▼":
        write(draw, xy, text, size, color, width=width, anchor="ma" if center else "la")
        return
    up, text = text[0] == "▲", text[2:]
    side = round(size * 0.62)
    x, y = xy
    if center:
        x -= (side + 10 + draw.textlength(text, font=font(size))) / 2
    y0 = y + size * 0.42
    base, tip = (y0 + side * 0.9, y0) if up else (y0, y0 + side * 0.9)
    draw.polygon([(x, base), (x + side, base), (x + side / 2, tip)], fill=color)
    write(draw, (x + side + 10, y), text, size, color, width=width and width - side - 10)


def rarity(card):
    return RARITY.get(card["rarity"], card["rarity"])


def trend(draw, box, card):
    values = [price for _, price in card["history"]]
    if len(values) < 3:
        return False
    x0, y0, x1, y1 = box
    low, high = min(values), max(values)
    days = [datetime.strptime(day, "%Y-%m-%d").toordinal() for day, _ in card["history"]]
    points = [(x0 + (day - days[0]) / (days[-1] - days[0]) * (x1 - x0),
               y1 - (value - low) / ((high - low) or 1) * (y1 - y0)) for day, value in zip(days, values)]
    draw.line(points, fill=GREEN, width=6, joint="curve")
    x, y = points[-1]
    draw.ellipse((x - 9, y - 9, x + 9, y + 9), fill=GREEN)
    return True


class Story:
    def __init__(self, data, slug, title, kicker, cards):
        self.slug, self.title, self.kicker, self.cards = slug, title, kicker, cards
        self.rate = data["fx"]["usdToCad"]
        day = datetime.strptime(data["pricesUpdated"][:10], "%Y-%m-%d")
        self.day = f"{day:%b} {day.day}, {day.year}"
        self.source = f"TCGplayer market price · {self.day} · 1 USD = {self.rate:.2f} CAD"

    def cad(self, card):
        return f"${card['usd'] * self.rate:,.0f} CAD"

    def usd(self, card):
        return f"${card['usd']:,.0f} USD"

    def post(self):
        image = Image.new("RGB", (1080, 1350), BG)
        draw = ImageDraw.Draw(image)
        write(draw, (60, 48), self.kicker.upper(), 30, GREEN)
        write(draw, (60, 84), self.title, 76, width=960)

        hero = self.cards[0]
        draw.rounded_rectangle((60, 206, 1020, 742), 28, fill=PANEL)
        place(image, hero, (84, 230), 349)
        x, width = 474, 510
        write(draw, (x, 238), "#1", 52, GREEN)
        write(draw, (x, 310), hero["name"], 50, width=width)
        write(draw, (x, 376), f"{hero.get('set') or hero['rarity']} · {hero['number']}", 27, MUTED, False, width)
        write(draw, (x, 428), self.cad(hero), 72, width=width)
        write(draw, (x, 520), self.usd(hero), 34, MUTED)
        write_change(draw, (x, 572), hero, 32, width)
        if trend(draw, (x + 6, 644, x + width - 30, 690), hero):
            first = datetime.strptime(hero["history"][0][0], "%Y-%m-%d")
            write(draw, (x, 704), f"Price since {first:%b} {first.day}", 20, MUTED, False)

        column = 222
        for i, card in enumerate(self.cards[1:5]):
            x = 60 + i * (column + 24)
            place(image, card, (x, 772), column)
            y = 772 + round(column * 88 / 63) + 12
            draw.ellipse((x - 14, 758, x + 48, 820), fill=GREEN)
            write(draw, (x + 17, 789), f"#{i + 2}", 27, BG, anchor="mm")
            write(draw, (x, y), card["name"], 26, width=column)
            write(draw, (x, y + 32), card.get("set") or f"{rarity(card)} · {card['number']}", 20, MUTED, False, column)
            write(draw, (x, y + 58), self.cad(card), 34, width=column)
            write_change(draw, (x, y + 102), card, 21, column)
        write(draw, (540, 1254), HANDLE, 28, anchor="ma")
        write(draw, (540, 1294), self.source, 22, MUTED, False, 960, "ma")
        return image

    # Instagram covers roughly the top 220 px and bottom 380 px of a Reel with its own controls.
    def reel_frames(self):
        def base():
            image = Image.new("RGB", (1080, 1920), BG)
            draw = ImageDraw.Draw(image)
            write(draw, (540, 232), self.kicker.upper(), 34, GREEN, anchor="ma")
            write(draw, (540, 274), self.title, 72, width=940, anchor="ma")
            return image, draw

        background, _ = base()
        ordered = list(enumerate(self.cards, 1))[::-1]

        # Intro: the cards fan in, so the first frame is already a usable cover.
        intro = background.copy()
        for rank, card in ordered:
            place(intro, card, (90 + (rank - 1) * 130, 560 + (rank - 1) * 60), 380)
        for _ in range(int(FPS * 1.1)):
            yield intro

        for rank, card in ordered:
            slide, draw = base()
            write(draw, (540, 1212), card["name"], 58, width=900, anchor="ma")
            detail = " · ".join(filter(None, [card.get("set"), card["rarity"], card["number"]]))
            write(draw, (540, 1284), detail, 30, MUTED, False, 900, "ma")
            write(draw, (540, 1326), self.cad(card), 92, anchor="ma")
            write(draw, (540, 1446), self.usd(card), 38, MUTED, anchor="ma")
            write_change(draw, (540, 1500), card, 36, center=True)
            total = int(FPS * (2.8 if rank == 1 else 2.0))
            for i in range(total):
                enter = min(1, i / (FPS * 0.35))
                ease = 1 - (1 - enter) ** 3
                frame = Image.blend(background, slide, ease) if ease < 1 else slide.copy()
                place(frame, card, (280 + round((1 - ease) * 820), 392), 520)
                badge = ImageDraw.Draw(frame)
                badge.ellipse((206, 400, 346, 540), fill=GREEN)
                write(badge, (276, 470), f"#{rank}", 60, BG, anchor="mm")
                yield frame

        recap, draw = base()
        for rank, card in enumerate(self.cards, 1):
            y = 400 + (rank - 1) * 214
            draw.rounded_rectangle((90, y, 990, y + 198), 24, fill=PANEL)
            place(recap, card, (110, y + 14), 122)
            write(draw, (258, y + 26), f"#{rank} {card['name']}", 36, width=400)
            write(draw, (258, y + 78), f"{card.get('set') or rarity(card)} · {card['number']}", 26, MUTED, False, 400)
            write_change(draw, (258, y + 122), card, 28, 400)
            write(draw, (964, y + 52), self.cad(card), 42, width=290, anchor="ra")
            write(draw, (964, y + 108), self.usd(card), 28, MUTED, False, anchor="ra")
        write(draw, (540, 1478), HANDLE, 34, anchor="ma")
        write(draw, (540, 1526), self.source, 25, MUTED, False, 900, "ma")
        for i in range(int(FPS * 3.5)):
            yield Image.blend(slide, recap, (i + 1) / 8) if i < 7 else recap

    def reel(self, path):
        process = subprocess.Popen(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920",
             "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-threads", "3", "-crf", "20",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)
        for frame in self.reel_frames():
            process.stdin.write(frame.tobytes())
        process.stdin.close()
        if process.wait():
            raise RuntimeError(f"ffmpeg failed on {path}")

    def caption(self):
        lines = [f"{self.title}: {self.kicker.lower()} ({self.day})", ""]
        for rank, card in enumerate(self.cards, 1):
            week = f" ({card['week']['percent'] + 0:+.1f}% this week)" if card["week"] else ""
            detail = ", ".join(filter(None, [card.get("set"), card["rarity"], card["number"]]))
            lines.append(f"{rank}. {card['name']} [{detail}]: {self.cad(card)} / {self.usd(card)}{week}")
        lines += ["", "Which one are you chasing?", "",
                  f"TCGplayer market prices for ungraded cards, converted at 1 USD = {self.rate:.4f} CAD. "
                  "Not financial advice.", ""]
        tag = "" if self.slug == "movers" else "#" + "".join(c for c in self.title if c.isalnum()) + " "
        return "\n".join(lines) + f"{tag}#PokemonTCG #PokemonCards #MegaEvolution #ChaseCards #PokemonCanada\n"


def stories(data):
    found = {}
    for item in data["sets"]:
        if item["cards"]:
            count = len(item["cards"])
            found[item["slug"]] = Story(data, item["slug"], item["name"], f"Top {count} chase cards", item["cards"])
    movers = [{**card, "set": item["name"]} for item in data["sets"] for card in item["cards"]
              if card["week"] and card["week"]["percent"] and card["usd"] >= MOVERS_MIN_USD]
    movers.sort(key=lambda card: -abs(card["week"]["percent"]))
    if movers:
        found["movers"] = Story(data, "movers", "Biggest movers", "Mega era · this week", movers[:5])
    return found


def build(job):
    story, with_reel = job
    folder = OUT / story.slug
    folder.mkdir(parents=True, exist_ok=True)
    story.post().save(folder / "post.jpg", quality=95, subsampling=0)  # Instagram's API only takes JPEG
    (folder / "caption.txt").write_text(story.caption())
    if with_reel:
        story.reel(folder / "reel.mp4")
    return folder.relative_to(ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("names", nargs="*", help="set slugs and/or 'movers' (default: all)")
    parser.add_argument("--no-reel", action="store_true", help="skip the videos")
    options = parser.parse_args()
    available = stories(json.loads((ROOT / "data.json").read_text()))
    unknown = set(options.names) - set(available)
    if unknown:
        parser.error(f"no cards for {', '.join(sorted(unknown))}; choose from {', '.join(available)}")
    jobs = [(available[name], not options.no_reel) for name in options.names or available]
    with ProcessPoolExecutor(max_workers=3) as pool:
        for folder in pool.map(build, jobs):
            print(folder)


if __name__ == "__main__":
    main()
