import json
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
DATA = json.loads((ROOT / "data.json").read_text())
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)


def font(size, bold=False):
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def fit_text(draw, text, max_width, start_size, bold=True):
    size = start_size
    while size > 20:
        selected = font(size, bold)
        box = draw.textbbox((0, 0), text, font=selected)
        if box[2] - box[0] <= max_width:
            return selected
        size -= 2
    return font(20, bold)


card = DATA["cards"][0]
cad = card["usd"] * DATA["usdToCad"]
card_image = Image.open(ROOT / card["image"]).convert("RGBA")
history = card["history"]
previous_usd = history[-2]
delta_usd = card["usd"] - previous_usd
delta_cad = delta_usd * DATA["usdToCad"]
delta_percent = (delta_usd / previous_usd) * 100
delta_sign = "+" if delta_usd >= 0 else "-"
delta_color = "#7ef29a" if delta_usd >= 0 else "#ff6b7a"


def resized_card(width):
    ratio = width / card_image.width
    return card_image.resize((width, round(card_image.height * ratio)), Image.Resampling.LANCZOS)


def paste_card(canvas, position, width):
    canvas.paste(resized_card(width), position, resized_card(width))

# 1080 x 1350 Instagram feed post.
post = Image.new("RGB", (1080, 1350), "#0b0d14")
draw = ImageDraw.Draw(post)
draw.rectangle((0, 0, 1080, 150), fill="#7ef29a")
draw.text((64, 43), "MEGA ERA · CHASE WATCH", font=font(46, True), fill="#0b0d14")
draw.rounded_rectangle((64, 205, 1016, 1190), 28, fill="#171a25", outline="#343849", width=3)
draw.text((105, 255), card["set"].upper(), font=font(30, True), fill="#7ef29a")
name_font = fit_text(draw, card["name"], 500, 58)
draw.text((105, 320), card["name"], font=name_font, fill="#f7f7f2")
draw.text((105, 445), "ILLUSTRATIVE MARKET VALUE", font=font(24), fill="#aeb3c4")
draw.text((105, 495), f"${cad:,.0f} CAD", font=font(62, True), fill="#ffffff")
draw.text((105, 575), f"${card['usd']:,.0f} USD", font=font(38, True), fill="#7ef29a")
draw.text((105, 665), "VS PRIOR WEEK", font=font(22), fill="#aeb3c4")
draw.text((105, 705), f"{delta_sign}${abs(delta_usd):,.0f} USD  ·  {delta_sign}{abs(delta_percent):.1f}%",
          font=font(31, True), fill=delta_color)
paste_card(post, (650, 250), 300)

draw.text((105, 785), "6-WEEK TREND · USD", font=font(24, True), fill="#aeb3c4")
plot = (190, 830, 975, 1040)
min_v, max_v = min(history), max(history)
pts = []
for i, value in enumerate(history):
    x = plot[0] + i * (plot[2] - plot[0]) / (len(history) - 1)
    y = plot[3] - (value - min_v) / (max_v - min_v or 1) * (plot[3] - plot[1])
    pts.append((x, y))
draw.line([(plot[0], plot[3]), (plot[2], plot[3])], fill="#343849", width=2)
draw.line([(plot[0], plot[1]), (plot[0], plot[3])], fill="#343849", width=2)
draw.line(pts, fill="#7ef29a", width=8, joint="curve")
for i, (x, y) in enumerate(pts):
    draw.ellipse((x - 8, y - 8, x + 8, y + 8), fill="#7ef29a")
    draw.text((x - 28, y - 32), f"${history[i]:,.0f}", font=font(18, True), fill="#f7f7f2")
for i, label in enumerate(DATA["historyLabels"]):
    x = plot[0] + i * (plot[2] - plot[0]) / (len(history) - 1)
    draw.text((x - 38, 1055), label.replace(" weeks ago", "w").replace(" week ago", "w").replace("This week", "Now"),
              font=font(15), fill="#aeb3c4")
draw.text((105, 815), f"${max_v:,.0f}", font=font(18), fill="#aeb3c4")
draw.text((105, 1025), f"${min_v:,.0f}", font=font(18), fill="#aeb3c4")
draw.text((64, 1260), "Illustrative data · verify identities and prices", font=font(22), fill="#aeb3c4")
post_path = OUT / "tcg-chase-post.png"
post.save(post_path)

caption = (
    f"{card['name']} is on the Mega-era chase watch.\n\n"
    f"Illustrative value: ${card['usd']:,.0f} USD / ${cad:,.0f} CAD\n"
    f"Week-over-week: {delta_sign}${abs(delta_usd):,.0f} USD ({delta_sign}{abs(delta_percent):.1f}%) / "
    f"{delta_sign}${abs(delta_cad):,.0f} CAD\n"
    f"Set: {card['set']}\n\n"
    "Prototype pricing only—card identity and live value should be verified before publishing.\n\n"
    "#PokemonTCG #TCG #MegaEvolution #ChaseCards #TradingCards"
)
(OUT / "tcg-chase-caption.txt").write_text(caption)


# 1080 x 1920 Reel, rendered as a short animated vertical video.
def reel_frame(progress):
    frame = Image.new("RGB", (1080, 1920), "#0b0d14")
    d = ImageDraw.Draw(frame)
    d.rectangle((0, 0, 1080, 175), fill="#7ef29a")
    d.text((64, 53), "MEGA ERA · CHASE WATCH", font=font(43, True), fill="#0b0d14")
    d.rounded_rectangle((64, 245, 1016, 1615), 32, fill="#171a25", outline="#343849", width=4)
    d.text((105, 315), card["set"].upper(), font=font(32, True), fill="#7ef29a")
    name_font = fit_text(d, card["name"], 850, 72)
    d.text((105, 405), card["name"], font=name_font, fill="#f7f7f2")

    if progress > 0.18:
        d.text((105, 575), "ILLUSTRATIVE VALUE", font=font(30), fill="#aeb3c4")
        d.text((105, 650), f"${cad:,.0f} CAD", font=font(66, True), fill="#ffffff")
    if progress > 0.34:
        d.text((105, 770), f"${card['usd']:,.0f} USD", font=font(48, True), fill="#7ef29a")
    if progress > 0.42:
        d.text((105, 920), "VS PRIOR WEEK",
               font=font(24), fill="#aeb3c4")
        d.text((105, 960), f"{delta_sign}${abs(delta_usd):,.0f} USD · {delta_sign}{abs(delta_percent):.1f}%",
               font=font(34, True), fill=delta_color)
    if progress > 0.28:
        paste_card(frame, (630, 550), 320)

    if progress > 0.48:
        chart_progress = min(1, (progress - 0.48) / 0.32)
        d.text((105, 1025), "6-WEEK TREND · USD", font=font(24, True), fill="#aeb3c4")
        plot = (190, 1080, 975, 1395)
        count = max(2, int(len(history) * chart_progress))
        visible = history[:count]
        min_v, max_v = min(history), max(history)
        d.line([(plot[0], plot[3]), (plot[2], plot[3])], fill="#343849", width=3)
        d.line([(plot[0], plot[1]), (plot[0], plot[3])], fill="#343849", width=3)
        pts = []
        for i, value in enumerate(visible):
            x = plot[0] + i * (plot[2] - plot[0]) / (len(history) - 1)
            y = plot[3] - (value - min_v) / (max_v - min_v or 1) * (plot[3] - plot[1])
            pts.append((x, y))
        d.line(pts, fill="#7ef29a", width=9, joint="curve")
        for x, y in pts:
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill="#7ef29a")
        d.text((105, 1070), f"${max_v:,.0f}", font=font(18), fill="#aeb3c4")
        d.text((105, 1380), f"${min_v:,.0f}", font=font(18), fill="#aeb3c4")
        for i, label in enumerate(DATA["historyLabels"][:count]):
            x = plot[0] + i * (plot[2] - plot[0]) / (len(history) - 1)
            d.text((x - 32, 1410), label.replace(" weeks ago", "w").replace(" week ago", "w").replace("This week", "Now"),
                   font=font(14), fill="#aeb3c4")

    if progress > 0.82:
        d.rounded_rectangle((105, 1510, 975, 1580), 20, fill="#7ef29a")
        d.text((300, 1530), "VERIFY BEFORE POSTING", font=font(30, True), fill="#0b0d14")
    d.text((64, 1795), "Prototype · not live market data", font=font(25), fill="#aeb3c4")
    return frame


reel_path = OUT / "tcg-chase-reel.mp4"
command = [
    "ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
    "-s", "1080x1920", "-r", "12", "-i", "-", "-an",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(reel_path),
]
process = subprocess.Popen(command, stdin=subprocess.PIPE)
try:
    for i in range(72):
        process.stdin.write(reel_frame(i / 71).tobytes())
finally:
    process.stdin.close()
    process.wait()
if process.returncode != 0:
    raise RuntimeError("ffmpeg failed to render Reel")

print(post_path)
print(reel_path)
print(OUT / "tcg-chase-caption.txt")
