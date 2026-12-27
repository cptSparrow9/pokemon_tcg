import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
data = json.loads((ROOT / "data.json").read_text())

def font(size, bold=False):
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

card = data["cards"][0]
cad = card["usd"] * data["usdToCad"]
img = Image.new("RGB", (1080, 1080), "#0b0d14")
draw = ImageDraw.Draw(img)
draw.rectangle((0, 0, 1080, 150), fill="#7ef29a")
draw.text((64, 42), "MEGA ERA · CHASE WATCH", font=font(48, True), fill="#0b0d14")

draw.rounded_rectangle((64, 190, 1016, 940), 28, fill="#171a25", outline="#343849", width=3)
draw.text((105, 235), card["set"].upper(), font=font(28, True), fill="#7ef29a")
name = card["name"]
draw.text((105, 295), name, font=font(54, True), fill="#f7f7f2")
draw.text((105, 410), "ILLUSTRATIVE PRICE", font=font(24), fill="#aeb3c4")
draw.text((105, 455), f"${cad:,.0f} CAD  ·  ${card['usd']:,.0f} USD", font=font(58, True), fill="#ffffff")

history = card["history"]
plot = (105, 690, 975, 840)
min_v, max_v = min(history), max(history)
pts = []
for i, v in enumerate(history):
    x = plot[0] + i * (plot[2]-plot[0])/(len(history)-1)
    y = plot[3] - (v-min_v)/(max_v-min_v or 1)*(plot[3]-plot[1])
    pts.append((x,y))
draw.line(pts, fill="#7ef29a", width=8, joint="curve")
for x,y in pts:
    draw.ellipse((x-8,y-8,x+8,y+8), fill="#7ef29a")

draw.text((64, 990), "Prototype · verify identities and prices before publishing", font=font(22), fill="#aeb3c4")
out = ROOT / "out"
out.mkdir(exist_ok=True)
img.save(out / "tcg-chase-post.png")
print(out / "tcg-chase-post.png")
