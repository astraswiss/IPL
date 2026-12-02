"""Renders the match report as a PNG image."""
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

FONTS = Path(__file__).parent / "fonts"
W = 1200
PAD = 48
ROW_H = 76
HEADER_H = 210
COLS_H = 46
FOOT_H = 64

BG = (18, 20, 26)
PANEL = (28, 31, 40)
PANEL_ALT = (33, 37, 47)
TEXT = (236, 238, 243)
MUTED = (140, 146, 160)
WIN = (46, 204, 113)
LOSS = (231, 76, 60)
ORANGE = (255, 85, 0)  # FACEIT orange
GOLD = (241, 196, 15)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def _kd_color(kd: float):
    if kd >= 1.2:
        return WIN
    if kd < 0.8:
        return LOSS
    return TEXT


AV = 48  # avatar size


def _avatar(data: bytes | None, nickname: str) -> Image.Image:
    """Circular avatar; falls back to the first letter on a colored circle."""
    size = AV * 2  # draw at 2x, downscale for smooth edges
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    pic = None
    if data:
        try:
            pic = ImageOps.fit(Image.open(io.BytesIO(data)).convert("RGB"), (size, size))
        except Exception as ex:
            import logging
            logging.getLogger("card").warning("cannot decode avatar for %s: %r", nickname, ex)
            pic = None
    if pic is None:
        pic = Image.new("RGB", (size, size), (70, 76, 92))
        ImageDraw.Draw(pic).text(
            (size / 2, size / 2), (nickname[:1] or "?").upper(),
            font=_font("InterDisplay-Bold.otf", 44), fill=TEXT, anchor="mm",
        )
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(pic, (0, 0), mask)
    return out.resize((AV, AV), Image.LANCZOS)


def render_card(match: dict, players: list[dict], mvp_nick: str | None) -> io.BytesIO:
    """match: {map, score, won}; players: dicts with nickname/kills/deaths/assists/kd/adr/hs."""
    h = HEADER_H + COLS_H + ROW_H * len(players) + FOOT_H + PAD
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    accent = WIN if match["won"] else LOSS

    # Header: accent bar, result, map, score
    d.rectangle([0, 0, W, 10], fill=accent)
    d.text((PAD, 44), "VICTORY" if match["won"] else "DEFEAT", font=_font("InterDisplay-Black.otf", 72), fill=accent)
    d.text((PAD, 132), match["map"].upper(), font=_font("InterDisplay-Bold.otf", 34), fill=MUTED)
    score = match["score"].replace(" ", "").replace("/", " : ")
    sf = _font("InterDisplay-Black.otf", 96)
    sw = d.textlength(score, font=sf)
    d.text((W - PAD - sw, 40), score, font=sf, fill=TEXT)

    # Column headers
    has_rating = any(p.get("rating") is not None for p in players)
    if has_rating:
        xs = {"kda": 560, "rating": 700, "kd": 820, "adr": 940, "hs": 1070}
    else:
        xs = {"kda": 640, "kd": 810, "adr": 950, "hs": 1090}
    cols = [("PLAYER", PAD + 18 + AV + 16, "l"), ("K / D / A", xs["kda"], "c")]
    if has_rating:
        cols.append(("RATING", xs["rating"], "c"))
    cols += [("K/D", xs["kd"], "c"), ("ADR", xs["adr"], "c"), ("HS%", xs["hs"], "c")]
    y = HEADER_H
    hf = _font("Inter-SemiBold.otf", 20)
    for label, x, align in cols:
        tw = d.textlength(label, font=hf)
        d.text((x - tw / 2 if align == "c" else x, y + 10), label, font=hf, fill=MUTED)
    y += COLS_H

    # Player rows
    nf = _font("Inter-SemiBold.otf", 30)
    vf = _font("Inter-Medium.otf", 30)
    for i, p in enumerate(players):
        d.rounded_rectangle([PAD, y, W - PAD, y + ROW_H - 8], radius=12,
                            fill=PANEL if i % 2 == 0 else PANEL_ALT)
        cy = y + (ROW_H - 8) / 2
        name = p["nickname"]
        av = _avatar(p.get("avatar"), name)
        img.paste(av, (PAD + 18, int(cy - AV / 2)), av)
        name_x = PAD + 18 + AV + 16
        d.text((name_x, cy), name, font=nf, fill=TEXT, anchor="lm")
        if mvp_nick and name == mvp_nick:
            nx = name_x + d.textlength(name, font=nf) + 16
            bf = _font("InterDisplay-Black.otf", 18)
            bw = d.textlength("MVP", font=bf) + 20
            d.rounded_rectangle([nx, cy - 15, nx + bw, cy + 15], radius=8, fill=GOLD)
            d.text((nx + bw / 2, cy), "MVP", font=bf, fill=BG, anchor="mm")
        values = [(f"{p['kills']} / {p['deaths']} / {p['assists']}", xs["kda"], TEXT)]
        if has_rating:
            r = p.get("rating")
            values.append((f"{r:.2f}" if r is not None else "-", xs["rating"],
                           _kd_color(r) if r is not None else MUTED))
        values += [
            (f"{p['kd']:.2f}", xs["kd"], _kd_color(p["kd"])),
            (f"{p['adr']:.0f}", xs["adr"], TEXT),
            (f"{p['hs']}%", xs["hs"], TEXT),
        ]
        for text, x, color in values:
            d.text((x, cy), text, font=vf, fill=color, anchor="mm")
        y += ROW_H

    # Footer
    ff = _font("Inter-Medium.otf", 20)
    d.text((PAD, h - PAD - 10), "FACEIT · CS2", font=ff, fill=MUTED, anchor="lm")
    d.rectangle([W - PAD - 60, h - PAD - 13, W - PAD, h - PAD - 7], fill=ORANGE)

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf
