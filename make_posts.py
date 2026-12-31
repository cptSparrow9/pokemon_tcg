#!/usr/bin/env python3
"""Turn data.json into Instagram posts, Reels and captions.

    python3 make_posts.py                          # every set, weekly movers and the era's top 5
    python3 make_posts.py ascended-heroes movers   # only these
    python3 make_posts.py --no-reel                # images and captions only

Each one lands in out/<name>/ as post.jpg (1080x1350), reel.mp4 (1080x1920) and caption.txt.
"""
import argparse
import json
import random
import subprocess
import tempfile
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

import music

ROOT = Path(__file__).parent
OUT = ROOT / "out"
CACHE = ROOT / "cache"

BG, PANEL, LINE = "#0b0d14", "#171a25", "#343849"
TEXT, MUTED, GREEN, RED = "#f7f7f2", "#aeb3c4", "#7ef29a", "#ff7d8a"
FPS = 30
FRAMES_PER_BEAT = round(FPS * music.BEAT)
HOOK, CARD, TOP_CARD, RECAP = 4, 4, 8, 8  # section lengths of a Reel, in beats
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
def art(card_id, url, width, box=False):
    path = CACHE / f"{card_id}.jpg"
    if not path.exists():
        CACHE.mkdir(exist_ok=True)
        request = urllib.request.Request(url, headers={"User-Agent": "tcg-chase-tracker/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            path.write_bytes(response.read())
    image = Image.open(path).convert("RGB")
    if box:
        # Product photos have a white background and need some air around them.
        height = round(width * 0.96)
        photo = ImageOps.contain(image, (round(width * 0.92), round(height * 0.92)), Image.Resampling.LANCZOS)
        image = Image.new("RGB", (width, height), "white")
        image.paste(photo, ((width - photo.width) // 2, (height - photo.height) // 2))
        image = image.convert("RGBA")
    else:
        height = round(width * 88 / 63)
        image = image.resize((width, height), Image.Resampling.LANCZOS).convert("RGBA")
    mask = Image.new("L", (width * 4, height * 4))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * 4 - 1, height * 4 - 1), round(width * 0.19), fill=255)
    image.putalpha(mask.resize((width, height), Image.Resampling.LANCZOS))
    return image


def place(canvas, card, xy, width, middle=False):
    """Paste the picture with its top left at xy, or with its vertical middle there."""
    image = art(card["id"], card["image"], width, card.get("box", False))
    canvas.paste(image, (xy[0], xy[1] - image.height // 2) if middle else xy, image)


def change(card):
    percent = card["week"]["percent"]
    if percent == 0:
        return "0.0% this week", MUTED
    return f"{'▲' if percent > 0 else '▼'} {abs(percent):.1f}% this week", GREEN if percent > 0 else RED


def write_change(draw, xy, card, size, width=None, center=False):
    """The arrow is drawn as a shape so it does not depend on the font having triangles."""
    if not card["week"]:
        return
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


def brief(card):
    """One short line: the set if the cards come from several, otherwise the rarity."""
    return " · ".join(filter(None, [card.get("set") or rarity(card), card["number"]]))


def full(card):
    return " · ".join(filter(None, [card.get("set"), card["rarity"], card["number"]]))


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
    question = "Which one would you pull?"
    picture = 520  # width of the main picture in a Reel
    pace = CARD
    basis = "TCGplayer market prices for ungraded cards"
    hashtags = "#PokemonTCG #PokemonCards #MegaEvolution #ChaseCards #PokemonCanada"

    def __init__(self, data, slug, title, kicker, cards, box=None):
        self.box = box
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
        write(draw, (x, 376), " · ".join(filter(None, [hero.get("set") or hero["rarity"], hero["number"]])), 27, MUTED, False, width)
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
            write(draw, (x, y + 32), card.get("set") or brief(card), 20, MUTED, False, column)
            write(draw, (x, y + 58), self.cad(card), 34, width=column)
            write_change(draw, (x, y + 102), card, 21, column)
        write(draw, (540, 1254), HANDLE, 28, anchor="ma")
        write(draw, (540, 1294), self.source, 22, MUTED, False, 960, "ma")
        return image

    def hook(self):
        """Two lines for the first second: small text, then the number that stops the scroll."""
        if self.slug == "movers":
            percent = self.cards[0]["week"]["percent"]
            return f"One card just {'jumped' if percent > 0 else 'dropped'}", f"{abs(percent):.0f}% this week"
        where = "One Mega era card" if self.slug == "mega-era" else f"One {self.title} card"
        return f"{where} is worth", self.cad(self.cards[0])

    # Instagram covers roughly the top 220 px and bottom 380 px of a Reel with its own controls.
    # Every section lasts a whole number of beats, so the cuts land on the music.
    def reel_frames(self):
        def base(header=True):
            image = Image.new("RGB", (1080, 1920), BG)
            draw = ImageDraw.Draw(image)
            if header:
                write(draw, (540, 232), self.kicker.upper(), 34, GREEN, anchor="ma")
                write(draw, (540, 274), self.title, 72, width=940, anchor="ma")
            return image, draw

        def blurred(card, width):
            image = Image.new("RGB", (1080, 1920), BG)
            place(image, card, ((1080 - width) // 2, 392), width)
            return image.filter(ImageFilter.GaussianBlur(38))

        first = self.cards[0]
        small, big = self.hook()
        tall = 88 / 63 if not first.get("box") else 0.96

        # The hook: readable from the very first frame, which is also the cover.
        hidden = Image.blend(blurred(first, 760 if tall > 1 else 900), Image.new("RGB", (1080, 1920), BG), 0.35)
        draw = ImageDraw.Draw(hidden)
        write(draw, (540, 610), small, 60, width=940, anchor="ma")
        falling = self.slug == "movers" and first["week"]["percent"] < 0
        write(draw, (540, 700), big, 150, RED if falling else GREEN, width=960, anchor="ma")
        write(draw, (540, 920), "Can you guess which?", 56, width=940, anchor="ma")
        for i in range(HOOK * FRAMES_PER_BEAT):
            # A slow push in, so it does not look like a still picture.
            margin = round(i * 0.5)
            yield hidden.resize((1080, 1920), Image.Resampling.BILINEAR,
                                (margin, margin * 16 / 9, 1080 - margin, 1920 - margin * 16 / 9))

        background, _ = base()
        mystery = blurred(first, self.picture).crop((0, 292, 1080, 1218))
        for rank, card in list(enumerate(self.cards, 1))[::-1]:
            slide, draw = base()
            waiting = 2 * FRAMES_PER_BEAT if rank == 1 else FRAMES_PER_BEAT
            total = (TOP_CARD if rank == 1 else self.pace) * FRAMES_PER_BEAT
            for i in range(total):
                shown = i >= waiting
                enter = min(1, i / 9)
                ease = 1 - (1 - enter) ** 3
                frame = background.copy()
                draw = ImageDraw.Draw(frame)
                if rank == 1 and not shown:
                    frame.paste(mystery, (0, 292))
                    draw = ImageDraw.Draw(frame)
                    write(draw, (540, 232), self.kicker.upper(), 34, GREEN, anchor="ma")
                    write(draw, (540, 274), self.title, 72, width=940, anchor="ma")
                    write(draw, (540, 1212), "And the #1 is…", 64, anchor="ma")
                else:
                    # The #1 card pops in on its reveal; the others slide in.
                    since = i - waiting if rank == 1 else i
                    pop = max(0, 1 - since / 8) ** 2 * 90 if rank == 1 else 0
                    width = self.picture + 2 * round((since * 0.25 + pop) / 2)
                    slide_x = 0 if rank == 1 else round((1 - ease) * 820)
                    place(frame, card, ((1080 - width) // 2 + slide_x, 755), width, middle=True)
                    write(draw, (540, 1212), card["name"], 58, width=900, anchor="ma")
                    write(draw, (540, 1284), full(card), 30, MUTED, False, 900, "ma")
                draw.ellipse((206, 400, 346, 540), fill=GREEN)
                write(draw, (276, 470), f"#{rank}", 60, BG, anchor="mm")
                if shown:
                    count = min(1, (i - waiting + 1) / 12)
                    price = {**card, "usd": card["usd"] * (1 - (1 - count) ** 3)}
                    write(draw, (540, 1326), self.cad(price), 92, anchor="ma")
                    if count == 1:
                        write(draw, (540, 1446), self.usd(card), 38, MUTED, anchor="ma")
                        write_change(draw, (540, 1500), card, 36, center=True)
                else:
                    write(draw, (540, 1326), "$ ? ? ?", 92, MUTED, anchor="ma")
                yield frame
            last = frame

        recap, draw = base()
        step = 950 // max(5, len(self.cards))
        for rank, card in enumerate(self.cards, 1):
            y = 392 + (rank - 1) * step
            middle = y + step // 2 - 6
            draw.rounded_rectangle((90, y, 990, y + step - 12), 22, fill=PANEL)
            if len(self.cards) > 5:
                place(recap, card, (106, middle), 86, middle=True)
                write(draw, (214, middle - 15 if card["week"] else middle), f"#{rank} {card['name']}", 36,
                      width=460, anchor="lm")
                write_change(draw, (214, middle + 8), card, 24, 460)
                write(draw, (964, middle - 15), self.cad(card), 40, width=280, anchor="rm")
                note = " · ".join(filter(None, [self.usd(card), card["number"]]))
                write(draw, (964, middle + 23), note, 24, MUTED, False, anchor="rm")
                continue
            place(recap, card, (110, middle), 109, middle=True)
            write(draw, (244, y + 18), f"#{rank} {card['name']}", 36, width=410)
            write(draw, (244, y + 67), brief(card), 26, MUTED, False, 410)
            write_change(draw, (244, y + 110), card, 28, 410)
            write(draw, (964, y + 41), self.cad(card), 42, width=290, anchor="ra")
            write(draw, (964, y + 97), self.usd(card), 28, MUTED, False, anchor="ra")
        y = 1350
        if self.box:
            line = f"Elite Trainer Box: {self.cad(self.box)}"
            if self.box["week"]:
                # Leave room on the right for the change.
                write(draw, (90, y), line, 34, width=590)
                write_change(draw, (700, y + 3), self.box, 28, 290)
            else:
                write(draw, (540, y), line, 38, width=900, anchor="ma")
            y += 58
        write(draw, (540, y), self.question, 44, GREEN, width=900, anchor="ma")
        write(draw, (540, y + 60), f"Follow {HANDLE} for weekly prices", 32, width=900, anchor="ma")
        write(draw, (540, y + 108), self.source, 24, MUTED, False, 900, "ma")
        for i in range(RECAP * FRAMES_PER_BEAT):
            yield Image.blend(last, recap, (i + 1) / 8) if i < 7 else recap

    def score(self):
        """Length in beats, where the music stops before the big reveal, and where the chimes go."""
        others = len(self.cards) - 1
        drop = HOOK + self.pace * others
        return drop + TOP_CARD + RECAP, drop, [HOOK + self.pace * i + 1 for i in range(others)]

    def reel(self, path):
        with tempfile.TemporaryDirectory() as folder:
            sound = Path(folder) / "music.wav"
            music.track(sound, *self.score())
            process = subprocess.Popen(
                ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920",
                 "-r", str(FPS), "-i", "-", "-i", str(sound), "-c:v", "libx264", "-threads", "3", "-crf", "20",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
                 "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)
            for frame in self.reel_frames():
                process.stdin.write(frame.tobytes())
            process.stdin.close()
            if process.wait():
                raise RuntimeError(f"ffmpeg failed on {path}")

    def caption(self):
        lines = [f"{self.title}: {self.kicker[0].lower() + self.kicker[1:]} ({self.day})", ""]
        for rank, card in enumerate(self.cards, 1):
            week = f" ({card['week']['percent'] + 0:+.1f}% this week)" if card["week"] else ""
            detail = card["number"] if card.get("box") else full(card).replace(" · ", ", ")
            detail = f" [{detail}]" if detail else ""
            lines.append(f"{rank}. {card['name']}{detail}: {self.cad(card)} / {self.usd(card)}{week}")
        if self.box:
            week = f" ({self.box['week']['percent'] + 0:+.1f}% this week)" if self.box["week"] else ""
            lines += ["", f"Elite Trainer Box: {self.cad(self.box)} / {self.usd(self.box)}{week}"]
        lines += ["", f"{self.question} Follow {HANDLE} for weekly prices.", "",
                  f"{self.basis}, converted at 1 USD = {self.rate:.4f} CAD. "
                  "Not financial advice.", ""]
        tag = "" if self.slug in ("movers", "mega-era", "etb", "etb-center") else "#" + "".join(c for c in self.title if c.isalnum()) + " "
        return "\n".join(lines) + f"{tag}{self.hashtags}\n"


class Boxes(Story):
    """Every set's Elite Trainer Box, ranked."""
    question = "Which box would you open?"
    picture = 740
    pace = 3
    basis = "TCGplayer market prices for the standard Elite Trainer Box (not the Pokémon Center version)"
    hashtags = "#PokemonTCG #EliteTrainerBox #PokemonCards #MegaEvolution #PokemonCanada"

    key, slug, title, kicker = "box", "etb", "Elite Trainer Boxes", "Every Mega era set, ranked"
    label = "Elite Trainer Box"

    def __init__(self, data):
        boxes = [{**item[self.key], "name": item["name"], "rarity": self.label, "box": True,
                  "number": "" if item["released"] else "Pre-order",
                  # Few pre-orders sell, so their weekly change is mostly noise.
                  "week": item[self.key]["week"] if item["released"] else None} for item in data["sets"] if item.get(self.key)]
        boxes.sort(key=lambda box: -box["usd"])
        super().__init__(data, self.slug, self.title, self.kicker, boxes)

    def hook(self):
        return f"One {self.label} now costs", self.cad(self.cards[0])


class CenterBoxes(Boxes):
    """The same ranking for the versions sold by Pokémon Center."""
    key, slug, title, kicker = "centerBox", "etb-center", "Pokémon Center ETBs", "Every Mega era set, ranked"
    label = "Pokémon Center ETB"
    basis = "TCGplayer market prices (resale, not Pokémon Center's own price) for the Pokémon Center Elite Trainer Box"
    hashtags = "#PokemonTCG #PokemonCenter #EliteTrainerBox #MegaEvolution #PokemonCanada"


class Guess(Story):
    """One card, three prices, a countdown, then the answer."""
    COUNT_FROM, ANSWER, END = 4, 16, 24  # beats

    def __init__(self, data, card):
        super().__init__(data, f"guess-{card['id']}", "What's it worth?", "Guess the price", [card])
        # Seeded, so the video, the image and the caption always show the same choices.
        chance = random.Random(f"{card['id']} {self.day}")
        value = card["usd"] * self.rate
        low, lower = chance.uniform(0.60, 0.72), chance.uniform(0.34, 0.46)
        high, higher = chance.uniform(1.38, 1.60), chance.uniform(1.95, 2.40)
        factors = sorted([1, *chance.choice([(lower, low), (low, high), (high, higher)])])
        self.answer = factors.index(1)
        self.choices = [f"${value * factor:,.0f} CAD" for factor in factors]

    def frame(self, seconds):
        card = self.cards[0]
        beat = seconds / music.BEAT
        answered = beat >= self.ANSWER
        image = Image.new("RGB", (1080, 1920), BG)
        draw = ImageDraw.Draw(image)
        write(draw, (540, 226), self.kicker.upper(), 34, GREEN, anchor="ma")
        write(draw, (540, 266), "The answer is…" if answered else self.title, 72, width=940, anchor="ma")

        since = seconds - self.ANSWER * music.BEAT
        pop = max(0, 1 - since / 0.27) ** 2 * 36 if answered else 0
        width = 424 + 2 * round((min(seconds, 8) * 3 + pop) / 2)
        place(image, card, ((1080 - width) // 2, 690 - round(width * 88 / 63) // 2), width)

        write(draw, (540, 1016), card["name"], 50, width=900, anchor="ma")
        if answered and card["week"]:
            write_change(draw, (540, 1076), card, 32, center=True)
        else:
            write(draw, (540, 1078), full(card), 28, MUTED, False, 900, "ma")
        for i, choice in enumerate(self.choices):
            y = 1130 + i * 116
            right = answered and i == self.answer
            # Each choice lights up in turn at the start.
            lit = not answered and i + 1 <= beat < i + 1.7
            draw.rounded_rectangle((150, y, 930, y + 100), 24, fill=GREEN if right else PANEL,
                                   outline=GREEN if lit else None, width=5)
            color = BG if right else LINE if answered else TEXT
            write(draw, (196, y + 50), "ABC"[i], 48, color if answered else GREEN, anchor="lm")
            write(draw, (560, y + 50), choice, 54, color, anchor="mm")

        if answered:
            write(draw, (540, 1486), f"Did you get it? Follow {HANDLE}", 34, width=900, anchor="ma")
            write(draw, (540, 1534), self.source, 23, MUTED, False, 900, "ma")
        else:
            write(draw, (540, 1488), "Comment A, B or C", 40, width=900, anchor="ma")
            left = min(5, (self.ANSWER - 2 - beat) * music.BEAT)
            if beat >= self.COUNT_FROM and left > 0:
                draw.ellipse((796, 400, 936, 540), fill=PANEL)
                draw.arc((796, 400, 936, 540), -90, -90 + 360 * left / 5, fill=GREEN, width=12)
                write(draw, (866, 470), str(int(-(-left // 1))), 64, anchor="mm")
        return image

    def reel_frames(self):
        for i in range(self.END * FRAMES_PER_BEAT):
            yield self.frame(i / FPS)

    def score(self):
        return self.END, self.ANSWER - 2, [1, 2, 3]

    def post(self):
        return self.frame(0).crop((0, 208, 1080, 1558))

    def caption(self):
        card = self.cards[0]
        lines = [f"Guess the price: {card['name']} ({self.day})", ""]
        lines += [f"{letter}) {choice}" for letter, choice in zip("ABC", self.choices)]
        lines += ["", "Comment A, B or C before the answer comes up.",
                  f"Follow {HANDLE} for weekly prices.", "",
                  f"{card['set']}, {card['rarity']}, {card['number']}. TCGplayer market price for an ungraded card, "
                  f"converted at 1 USD = {self.rate:.4f} CAD. Not financial advice.", "",
                  "#PokemonTCG #PokemonCards #MegaEvolution #GuessThePrice #PokemonCanada"]
        return "\n".join(lines) + "\n"


class Versus(Story):
    """One set's standard Elite Trainer Box against its Pokémon Center one, a row at a time."""
    # Packs and promo cards in (standard, Pokémon Center). Only add a set after checking its contents.
    CONTENTS = {"ascended-heroes": ((9, 1), (11, 2))}
    ROWS, END = (4, 8, 14), 28  # beats

    def __init__(self, data, item):
        self.boxes = [{**item[key], "box": True} for key in ("box", "centerBox")]
        self.contents = self.CONTENTS[item["slug"]]
        super().__init__(data, f"versus-{item['slug']}", item["name"], "Standard vs Pokémon Center", self.boxes)
        self.extra = f"${(self.boxes[1]['usd'] - self.boxes[0]['usd']) * self.rate:,.0f}"
        self.per_pack = [f"${box['usd'] * self.rate / packs:,.0f}" for box, (packs, _) in zip(self.boxes, self.contents)]

    def frame(self, seconds):
        beat = seconds / music.BEAT
        image = Image.new("RGB", (1080, 1920), BG)
        draw = ImageDraw.Draw(image)
        write(draw, (540, 226), f"{self.title} Elite Trainer Box".upper(), 34, GREEN, width=940, anchor="ma")
        write(draw, (540, 270), f"Same set. {self.extra} more?", 76, width=960, anchor="ma")
        for box, label, x, color in zip(self.boxes, ("Standard", "Pokémon Center"), (305, 775), (TEXT, GREEN)):
            width = 416 + 2 * round(min(seconds, 14) * 0.9)
            place(image, box, (x - width // 2, 600), width, middle=True)
            write(draw, (x, 826), label, 36, MUTED, width=440, anchor="ma")
            write(draw, (x, 868), self.cad(box), 76, color, width=440, anchor="ma")
            write(draw, (x, 964), self.usd(box), 30, MUTED, False, anchor="ma")
        (packs, promos), (more_packs, more_promos) = self.contents
        rows = [("Booster packs", packs, more_packs), ("Promo cards", promos, more_promos),
                ("Price per pack", *self.per_pack)]
        for i, ((label, left, right), start) in enumerate(zip(rows, self.ROWS)):
            y, last = 1022 + i * 116, i == len(rows) - 1
            shown = beat >= start
            draw.rounded_rectangle((90, y, 990, y + 102), 22, fill=PANEL,
                                   outline=GREEN if last and shown else None, width=4)
            write(draw, (540, y + 51), label, 36, TEXT if shown else MUTED, anchor="mm")
            # Each number lands a little large and settles.
            size = 60 + round(max(0, 1 - (seconds - start * music.BEAT) / 0.25) * 24) if shown else 60
            for x, value, color in ((215, left, TEXT), (865, right, GREEN)):
                write(draw, (x, y + 51), str(value) if shown else "?", size, color if shown else MUTED, anchor="mm")
        if beat >= self.ROWS[-1] + 4:
            write(draw, (540, 1380), "Which one would you buy?", 48, GREEN, width=900, anchor="ma")
            write(draw, (540, 1446), f"Comment below · Follow {HANDLE}", 32, width=900, anchor="ma")
        else:
            write(draw, (540, 1396), "What do you get for it?", 48, width=900, anchor="ma")
        write(draw, (540, 1502), f"{self.source} · Per pack = box price ÷ packs", 22, MUTED, False, 940, "ma")
        return image

    def reel_frames(self):
        for i in range(self.END * FRAMES_PER_BEAT):
            yield self.frame(i / FPS)

    def score(self):
        return self.END, self.ROWS[-1] - 2, list(self.ROWS[:-1])

    def post(self):
        return self.frame(self.END * music.BEAT).crop((0, 208, 1080, 1558))

    def caption(self):
        lines = [f"{self.title}: standard or Pokémon Center Elite Trainer Box? ({self.day})", ""]
        for name, box, (packs, promos), each in zip(("Standard", "Pokémon Center"), self.boxes, self.contents, self.per_pack):
            lines.append(f"{name}: {self.cad(box)} / {self.usd(box)}. {packs} packs, "
                         f"{promos} promo card{'s' if promos > 1 else ''}, about {each} CAD per pack")
        lines += ["", f"That's {self.extra} CAD more. Which one would you buy, and would you open it or keep it sealed?",
                  f"Follow {HANDLE} for weekly prices.", "",
                  "TCGplayer market prices (resale, not store prices), converted at "
                  f"1 USD = {self.rate:.4f} CAD. Price per pack is the box price divided by its packs. "
                  "The box design is different too. Not financial advice.", "",
                  f"#{''.join(self.title.split())} #PokemonTCG #EliteTrainerBox #PokemonCenter #PokemonCanada"]
        return "\n".join(lines) + "\n"


class Upcoming(Story):
    """The next set: its dates and pre-order prices. No day count, as Reels are watched for days."""
    # First day of prerelease events. Only add a set after checking both dates on pokemon.com.
    PRERELEASE = {"flowing-fists": "2027-01-23"}
    NAME, EVENTS, RELEASE, PRICES, ASK, END = 4, 6, 9, 14, 18, 28  # beats

    def __init__(self, data, item):
        self.boxes = [{**item[key], "box": True} for key in ("box", "centerBox")]
        super().__init__(data, f"upcoming-{item['slug']}", item["name"], "Next Pokémon set", self.boxes)
        self.events, self.release = (datetime.strptime(day, "%Y-%m-%d")
                                     for day in (self.PRERELEASE[item["slug"]], item["release"]))

    @lru_cache(None)
    def hidden(self):
        image = Image.new("RGB", (1080, 1920), BG)
        place(image, self.boxes[0], (90, 392), 900)
        image = Image.blend(image.filter(ImageFilter.GaussianBlur(38)), Image.new("RGB", (1080, 1920), BG), 0.35)
        draw = ImageDraw.Draw(image)
        write(draw, (540, 600), "The next Pokémon set drops", 60, width=940, anchor="ma")
        write(draw, (540, 690), f"{self.release:%b} {self.release.day}".upper(), 210, GREEN, width=960, anchor="ma")
        write(draw, (540, 950), "Do you know which one?", 56, width=940, anchor="ma")
        return image

    def frame(self, seconds):
        beat = seconds / music.BEAT
        if beat < self.NAME:
            margin = round(seconds * FPS * 0.5)
            return self.hidden().resize((1080, 1920), Image.Resampling.BILINEAR,
                                        (margin, margin * 16 / 9, 1080 - margin, 1920 - margin * 16 / 9))
        image = Image.new("RGB", (1080, 1920), BG)
        draw = ImageDraw.Draw(image)
        write(draw, (540, 226), self.kicker.upper(), 34, GREEN, anchor="ma")
        write(draw, (540, 266), self.title, 84, width=940, anchor="ma")

        def settle(start):
            return max(0, 1 - (seconds - start * music.BEAT) / 0.25)

        rows = [("Early events", f"From {self.events:%b} {self.events.day}", self.EVENTS),
                ("Release day", f"{self.release:%a}, {self.release:%b} {self.release.day}", self.RELEASE)]
        for i, (label, value, start) in enumerate(rows):
            y, shown = 392 + i * 116, beat >= start
            draw.rounded_rectangle((90, y, 990, y + 102), 22, fill=PANEL)
            write(draw, (130, y + 51), label, 38, TEXT if shown else MUTED, anchor="lm")
            write(draw, (950, y + 51), value if shown else "?", 50 + round(settle(start) * 16) if shown else 50,
                  GREEN if shown else MUTED, anchor="rm")
        priced = beat >= self.PRICES
        for box, label, x in zip(self.boxes, ("Elite Trainer Box", "Pokémon Center ETB"), (305, 775)):
            pop = settle(self.NAME) * 50
            width = 416 + 2 * round(((seconds - self.NAME * music.BEAT) * 1.8 + pop) / 2)
            place(image, box, (x - width // 2, 856), width, middle=True)
            write(draw, (x, 1082), label, 36, MUTED, width=440, anchor="ma")
            # The label and price sit on fixed lines while the pictures grow above them.
            size = 76 + round(settle(self.PRICES) * 14) if priced else 76
            write(draw, (x, 1170), self.cad(box) if priced else "$ ? ? ?", size, TEXT if priced else MUTED,
                  width=450, anchor="mm")
            if priced:
                write(draw, (x, 1222), f"{self.usd(box)} · Pre-order", 30, MUTED, False, anchor="ma")
        if beat >= self.ASK:
            write(draw, (540, 1316), "Pre-order now or wait?", 56, GREEN, width=900, anchor="ma")
            write(draw, (540, 1396), f"Comment below · Follow {HANDLE}", 32, width=900, anchor="ma")
        write(draw, (540, 1470), self.source, 24, MUTED, False, 900, "ma")
        return image

    def reel_frames(self):
        for i in range(self.END * FRAMES_PER_BEAT):
            yield self.frame(i / FPS)

    def score(self):
        return self.END, self.PRICES - 2, [self.EVENTS, self.RELEASE]

    def post(self):
        return self.frame(self.END * music.BEAT).crop((0, 208, 1080, 1558))

    def caption(self):
        standard, center = self.boxes
        lines = [f"{self.title} is the next Pokémon TCG set. It comes out {self.release:%A}, {self.release:%B} "
                 f"{self.release.day}, with early events from {self.events:%B} {self.events.day}.", "",
                 f"Pre-order prices on {self.day}:",
                 f"Elite Trainer Box: {self.cad(standard)} / {self.usd(standard)}",
                 f"Pokémon Center Elite Trainer Box: {self.cad(center)} / {self.usd(center)}", "",
                 f"Are you pre-ordering or waiting? Follow {HANDLE} for weekly prices.", "",
                 f"TCGplayer market prices (resale, not store prices), converted at 1 USD = {self.rate:.4f} CAD. "
                 "Pre-order prices can still move a lot before release. Not financial advice.", "",
                 f"#{''.join(self.title.split())} #PokemonTCG #EliteTrainerBox #MegaEvolution #PokemonCanada"]
        return "\n".join(lines) + "\n"


def stories(data):
    found = {}
    for item in data["sets"]:
        if item["cards"]:
            count = len(item["cards"])
            found[item["slug"]] = Story(data, item["slug"], item["name"], f"Top {count} chase cards", item["cards"], item.get("box"))
    movers = [{**card, "set": item["name"]} for item in data["sets"] for card in item["cards"]
              if card["week"] and card["week"]["percent"] and card["usd"] >= MOVERS_MIN_USD]
    movers.sort(key=lambda card: -abs(card["week"]["percent"]))
    everything = sorted(({**card, "set": item["name"]} for item in data["sets"] for card in item["cards"]),
                        key=lambda card: -card["usd"])
    found["mega-era"] = Story(data, "mega-era", "Mega era", "Top 5 most expensive", everything[:5])
    for card in everything:
        found[f"guess-{card['id']}"] = Guess(data, card)
    for kind in (Boxes, CenterBoxes):
        if sum(1 for item in data["sets"] if item.get(kind.key)) > 1:
            found[kind.slug] = kind(data)
    for item in data["sets"]:
        if item["slug"] in Versus.CONTENTS and item.get("box") and item.get("centerBox"):
            found[f"versus-{item['slug']}"] = Versus(data, item)
        if item["slug"] in Upcoming.PRERELEASE and not item["released"] and item.get("box") and item.get("centerBox"):
            found[f"upcoming-{item['slug']}"] = Upcoming(data, item)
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
    parser.add_argument("names", nargs="*", help="set slugs, 'movers', 'mega-era', 'etb' and/or 'etb-center' (default: all)")
    parser.add_argument("--no-reel", action="store_true", help="skip the videos")
    options = parser.parse_args()
    available = stories(json.loads((ROOT / "data.json").read_text()))
    everything = [name for name in available if not name.startswith("guess-")]
    unknown = set(options.names) - set(available)
    if unknown:
        parser.error(f"no cards for {', '.join(sorted(unknown))}; choose from {', '.join(everything)}, guess-<card id>")
    jobs = [(available[name], not options.no_reel) for name in options.names or everything]
    with ProcessPoolExecutor(max_workers=3) as pool:
        for folder in pool.map(build, jobs):
            print(folder)


if __name__ == "__main__":
    main()
