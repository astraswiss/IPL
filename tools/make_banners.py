"""Generate the channel banners in banners/ (run: python3 tools/make_banners.py).

Static PNG banners 1200x400 for most channels, an animated GIF for the welcome room.
Brand APL: red #E63946 on red so dark it is almost black #140A0B, Big Shoulders Display Black.
"""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "banners"
FONT = ROOT / "fonts" / "BigShouldersDisplay.ttf"
INTER = ROOT / "fonts" / "Inter-SemiBold.otf"
W, H = 1200, 400
BG = (20, 8, 10)
PANEL = (38, 14, 17)
GREEN = (230, 57, 70)   # brand accent (name kept from the first, green, version)
TEXT = (245, 234, 235)
MUTED = (168, 128, 132)


@lru_cache(maxsize=128)
def bs(size):
    f = ImageFont.truetype(str(FONT), max(1, int(size)))
    f.set_variation_by_name("Black")
    return f


def inter(size):
    return ImageFont.truetype(str(INTER), size)


def base():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # subtle diagonal stripes on the right
    for x in range(760, W + 400, 46):
        d.line([(x, H), (x + 260, 0)], fill=PANEL, width=14)
    d.rectangle([0, H - 8, W, H], fill=GREEN)
    d.text((70, 70), "APL", font=bs(48), fill=GREEN, anchor="lm")
    return img, d


# --- simple line icons, drawn in a box of size s at (x, y) ---

def icon_rules(d, x, y, s):
    d.rounded_rectangle([x, y, x + s * 0.78, y + s], radius=s * 0.08, outline=GREEN, width=10)
    for i in range(3):
        yy = y + s * (0.3 + i * 0.2)
        d.line([(x + s * 0.17, yy), (x + s * 0.61, yy)], fill=GREEN, width=10)


def icon_check(d, x, y, s):
    d.ellipse([x, y, x + s, y + s], outline=GREEN, width=10)
    d.line([(x + s * 0.27, y + s * 0.52), (x + s * 0.44, y + s * 0.68), (x + s * 0.74, y + s * 0.34)],
           fill=GREEN, width=12, joint="curve")


def icon_trophy(d, x, y, s):
    d.rounded_rectangle([x + s * 0.2, y, x + s * 0.8, y + s * 0.55], radius=s * 0.18, outline=GREEN, width=10)
    d.arc([x, y + s * 0.05, x + s * 0.36, y + s * 0.4], 90, 270, fill=GREEN, width=10)
    d.arc([x + s * 0.64, y + s * 0.05, x + s, y + s * 0.4], 270, 90, fill=GREEN, width=10)
    d.line([(x + s * 0.5, y + s * 0.55), (x + s * 0.5, y + s * 0.8)], fill=GREEN, width=10)
    d.rounded_rectangle([x + s * 0.25, y + s * 0.8, x + s * 0.75, y + s], radius=6, outline=GREEN, width=10)


def icon_gift(d, x, y, s):
    d.rounded_rectangle([x, y + s * 0.3, x + s, y + s], radius=s * 0.06, outline=GREEN, width=10)
    d.line([(x, y + s * 0.5), (x + s, y + s * 0.5)], fill=GREEN, width=10)
    d.line([(x + s * 0.5, y + s * 0.3), (x + s * 0.5, y + s)], fill=GREEN, width=10)
    d.ellipse([x + s * 0.2, y, x + s * 0.5, y + s * 0.3], outline=GREEN, width=9)
    d.ellipse([x + s * 0.5, y, x + s * 0.8, y + s * 0.3], outline=GREEN, width=9)


def icon_bars(d, x, y, s):
    for i, h in enumerate([0.45, 0.75, 1.0]):
        bx = x + i * s * 0.36
        d.rounded_rectangle([bx, y + s * (1 - h), bx + s * 0.26, y + s], radius=8, outline=GREEN, width=10)


def icon_megaphone(d, x, y, s):
    d.polygon([(x, y + s * 0.35), (x + s * 0.3, y + s * 0.35), (x + s * 0.85, y + s * 0.05),
               (x + s * 0.85, y + s * 0.95), (x + s * 0.3, y + s * 0.65), (x, y + s * 0.65)], outline=GREEN, width=10)
    d.line([(x + s * 0.15, y + s * 0.65), (x + s * 0.25, y + s)], fill=GREEN, width=10)


def static(name, title, subtitle, icon):
    img, d = base()
    size = 150
    while d.textlength(title, font=bs(size)) > 800:
        size -= 6
    d.text((66, 200), title, font=bs(size), fill=TEXT, anchor="lm")
    d.text((70, 300), subtitle, font=inter(32), fill=GREEN, anchor="lm")
    icon(d, 940, 110, 180)
    img.save(OUT / f"{name}.png", optimize=True)


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def mix(c, a):
    return tuple(int(BG[i] + (c[i] - BG[i]) * a) for i in range(3))


def welcome_gif():
    frames, fps, total = [], 20, 3.2
    tx = 70 + ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength("APL", font=bs(250)) + 44
    for k in range(int(fps * total)):
        t = k / fps
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        sweep = ease(t / 0.9)
        for x in range(760, W + 400, 46):
            d.line([(x + (1 - sweep) * 500, H), (x + 260 + (1 - sweep) * 500, 0)], fill=PANEL, width=14)
        bar = ease(t / 0.7)
        d.rectangle([0, H - 8, W * bar, H], fill=GREEN)
        q = ease((t - 0.1) / 0.6)
        d.text((70, 200), "APL", font=bs(int(250 * (0.85 + 0.15 * q))), fill=mix(GREEN, q), anchor="lm")
        p = ease((t - 0.5) / 0.6)
        d.text((tx + (1 - p) * 40, 178), "MIRË SE VINI", font=bs(104), fill=mix(TEXT, p), anchor="lm")
        s = ease((t - 0.95) / 0.6)
        d.text((tx + 6, 262), "Liga shqiptare e CS2 në FACEIT", font=inter(34), fill=mix(GREEN, s), anchor="lm")
        frames.append(img.quantize(colors=48, method=Image.Quantize.MEDIANCUT))
    # hold the last frame, then loop
    durations = [int(1000 / fps)] * (len(frames) - 1) + [3500]
    frames[0].save(OUT / "benvenuto.gif", save_all=True, append_images=frames[1:], duration=durations,
                   loop=0, optimize=True, disposal=1)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    welcome_gif()
    static("regole", "RREGULLAT", "Lexoji para se të hysh", icon_rules)
    static("verifica", "VERIFIKIMI", "Hyr me FACEIT dhe je brenda për pak sekonda", icon_check)
    static("annunci", "NJOFTIME", "Të rejat zyrtare të APL", icon_megaphone)
    static("partite", "NDESHJET", "Raporti i çdo ndeshjeje të anëtarëve", icon_bars)
    for f in sorted(OUT.iterdir()):
        print(f.name, f.stat().st_size // 1024, "KiB")
