"""Renders the match report as a PNG image."""
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).parent / "fonts"
W = 1200
PAD = 48
ROW_H = 66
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


TEAM_H = 56


def render_card(match: dict, teams: list[dict], mvp_nick: str | None) -> io.BytesIO:
    """match: {map, score, won}; teams: [{score, players}] with our team first.
    Players: nickname/kills/deaths/assists/kd/adr/hs, optional badges and linked=True."""
    n_rows = sum(len(t["players"]) for t in teams)
    h = HEADER_H + COLS_H + TEAM_H * len(teams) + ROW_H * n_rows + 16 * (len(teams) - 1) + FOOT_H + PAD
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    accent = WIN if match["won"] else LOSS

    # Header: accent bar, result, map, score
    d.rectangle([0, 0, W, 10], fill=accent)
    d.text((PAD, 44), "VITTORIA" if match["won"] else "SCONFITTA", font=_font("InterDisplay-Black.otf", 72), fill=accent)
    d.text((PAD, 132), match["map"].upper(), font=_font("InterDisplay-Bold.otf", 34), fill=MUTED)
    score = match["score"].replace(" ", "").replace("/", " : ")
    sf = _font("InterDisplay-Black.otf", 96)
    sw = d.textlength(score, font=sf)
    d.text((W - PAD - sw, 40), score, font=sf, fill=TEXT)

    # Column headers
    xs = {"kda": 640, "kd": 810, "adr": 950, "hs": 1090}
    cols = [("GIOCATORE", PAD + 24, "l"), ("K / D / A", xs["kda"], "c"),
            ("K/D", xs["kd"], "c"), ("ADR", xs["adr"], "c"), ("HS%", xs["hs"], "c")]
    y = HEADER_H
    hf = _font("Inter-SemiBold.otf", 20)
    for label, x, align in cols:
        tw = d.textlength(label, font=hf)
        d.text((x - tw / 2 if align == "c" else x, y + 10), label, font=hf, fill=MUTED)
    y += COLS_H

    nf = _font("Inter-SemiBold.otf", 28)
    vf = _font("Inter-Medium.otf", 28)
    bf = _font("InterDisplay-Black.otf", 17)
    tf = _font("InterDisplay-Black.otf", 22)
    for ti, team in enumerate(teams):
        ours = ti == 0
        team_won = match["won"] if ours else not match["won"]
        tcol = WIN if team_won else LOSS
        label = "LA TUA SQUADRA" if ours else "AVVERSARI"
        d.rectangle([PAD, y + 14, PAD + 6, y + TEAM_H - 14], fill=tcol)
        d.text((PAD + 20, y + TEAM_H / 2), f"{label}  ·  {team['score']}", font=tf, fill=tcol, anchor="lm")
        y += TEAM_H
        for i, p in enumerate(team["players"]):
            linked = p.get("linked")
            fill = (40, 45, 58) if linked else (PANEL if i % 2 == 0 else PANEL_ALT)
            d.rounded_rectangle([PAD, y, W - PAD, y + ROW_H - 8], radius=12, fill=fill)
            if linked:
                d.rounded_rectangle([PAD, y, PAD + 6, y + ROW_H - 8], radius=3, fill=ORANGE)
            cy = y + (ROW_H - 8) / 2
            name = p["nickname"]
            name_x = PAD + 24
            d.text((name_x, cy), name, font=nf, fill=TEXT if linked else (200, 204, 214), anchor="lm")
            tags = [("MVP", GOLD)] if mvp_nick and name == mvp_nick else []
            tags += p.get("badges", [])
            nx = name_x + d.textlength(name, font=nf) + 14
            limit = xs["kda"] - 105  # keep clear of the K/D/A column
            for blabel, color in tags:
                bw = d.textlength(blabel, font=bf) + 18
                if nx + bw > limit:
                    break
                d.rounded_rectangle([nx, cy - 14, nx + bw, cy + 14], radius=7, fill=color)
                d.text((nx + bw / 2, cy), blabel, font=bf, fill=BG, anchor="mm")
                nx += bw + 7
            values = [
                (f"{p['kills']} / {p['deaths']} / {p['assists']}", xs["kda"], TEXT),
                (f"{p['kd']:.2f}", xs["kd"], _kd_color(p["kd"])),
                (f"{p['adr']:.0f}", xs["adr"], TEXT),
                (f"{p['hs']}%", xs["hs"], TEXT),
            ]
            for text, x, color in values:
                d.text((x, cy), text, font=vf, fill=color, anchor="mm")
            y += ROW_H
        y += 16

    # Footer
    ff = _font("Inter-Medium.otf", 20)
    d.text((PAD, h - PAD - 10), "FACEIT · CS2", font=ff, fill=MUTED, anchor="lm")
    d.rectangle([W - PAD - 60, h - PAD - 13, W - PAD, h - PAD - 7], fill=ORANGE)

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


TOP_N = 15  # rows shown on the board images; everyone else uses /rank

LEVEL_RGB = {
    1: (238, 238, 238), 2: (28, 228, 0), 3: (28, 228, 0),
    4: (255, 200, 0), 5: (255, 200, 0), 6: (255, 200, 0), 7: (255, 200, 0),
    8: (255, 99, 9), 9: (255, 99, 9), 10: (254, 31, 0),
}


def render_leaderboard(title: str, rows: list[dict], updated: str) -> io.BytesIO:
    """rows: [{nickname, level, elo}] sorted by elo, highest first."""
    row_h = 64
    head_h = 170
    extra = max(len(rows) - TOP_N, 0)
    rows = rows[:TOP_N]
    h = head_h + 40 + row_h * max(len(rows), 1) + (56 if extra else 0) + FOOT_H + PAD
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=ORANGE)
    d.text((PAD, 44), "CLASSIFICA ELO", font=_font("InterDisplay-Black.otf", 64), fill=TEXT)
    d.text((PAD, 120), title.upper(), font=_font("InterDisplay-Bold.otf", 28), fill=MUTED)

    hf = _font("Inter-SemiBold.otf", 20)
    y = head_h
    d.text((PAD + 24, y), "#", font=hf, fill=MUTED)
    d.text((PAD + 110, y), "GIOCATORE", font=hf, fill=MUTED)
    d.text((880, y), "LIVELLO", font=hf, fill=MUTED, anchor="ma")
    d.text((W - PAD - 24, y), "ELO", font=hf, fill=MUTED, anchor="ra")
    y += 40

    rf = _font("InterDisplay-Black.otf", 30)
    nf = _font("Inter-SemiBold.otf", 30)
    vf = _font("Inter-Medium.otf", 30)
    lf = _font("InterDisplay-Black.otf", 22)
    medal = {1: GOLD, 2: (192, 198, 210), 3: (205, 127, 50)}
    if not rows:
        d.text((W / 2, y + 30), "Ancora nessun giocatore verificato", font=vf, fill=MUTED, anchor="mm")
    for i, r in enumerate(rows, start=1):
        d.rounded_rectangle([PAD, y, W - PAD, y + row_h - 8], radius=12,
                            fill=PANEL if i % 2 else PANEL_ALT)
        cy = y + (row_h - 8) / 2
        d.text((PAD + 32, cy), str(i), font=rf, fill=medal.get(i, MUTED), anchor="mm")
        d.text((PAD + 110, cy), r["nickname"], font=nf, fill=TEXT, anchor="lm")
        lvl = r.get("level") or 0
        col = LEVEL_RGB.get(lvl, MUTED)
        d.ellipse([880 - 22, cy - 22, 880 + 22, cy + 22], outline=col, width=4)
        d.text((880, cy), str(lvl or "-"), font=lf, fill=col, anchor="mm")
        d.text((W - PAD - 24, cy), f"{r.get('elo') or '-'}", font=vf, fill=TEXT, anchor="rm")
        y += row_h

    if extra:
        d.text((W / 2, y + 22), f"…e altri {extra} giocatori · usa /rank per la tua posizione",
               font=_font("Inter-Medium.otf", 24), fill=MUTED, anchor="mm")
    ff = _font("Inter-Medium.otf", 20)
    d.text((PAD, h - PAD - 10), f"FACEIT · CS2 · aggiornata il {updated}", font=ff, fill=MUTED, anchor="lm")
    d.rectangle([W - PAD - 60, h - PAD - 13, W - PAD, h - PAD - 7], fill=ORANGE)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


def render_league(title: str, month_label: str, rows: list[dict], min_stack: int = 1) -> io.BytesIO:
    """rows: [{nickname, points, wins, losses}] sorted, best first."""
    row_h = 64
    head_h = 170
    extra = max(len(rows) - TOP_N, 0)
    rows = rows[:TOP_N]
    h = head_h + 40 + row_h * max(len(rows), 1) + (56 if extra else 0) + FOOT_H + PAD
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=GOLD)
    d.text((PAD, 44), "LEAGUE DEL MESE", font=_font("InterDisplay-Black.otf", 64), fill=TEXT)
    d.text((PAD, 120), f"{title} · {month_label}".upper(), font=_font("InterDisplay-Bold.otf", 28), fill=MUTED)
    hf = _font("Inter-SemiBold.otf", 20)
    y = head_h
    d.text((PAD + 24, y), "#", font=hf, fill=MUTED)
    d.text((PAD + 110, y), "GIOCATORE", font=hf, fill=MUTED)
    d.text((850, y), "V - S", font=hf, fill=MUTED, anchor="ma")
    d.text((W - PAD - 24, y), "PUNTI", font=hf, fill=MUTED, anchor="ra")
    y += 40
    rf = _font("InterDisplay-Black.otf", 30)
    nf = _font("Inter-SemiBold.otf", 30)
    vf = _font("Inter-Medium.otf", 30)
    pf = _font("InterDisplay-Black.otf", 32)
    medal = {1: GOLD, 2: (192, 198, 210), 3: (205, 127, 50)}
    if not rows:
        d.text((W / 2, y + 30), "Ancora nessuna partita questo mese", font=vf, fill=MUTED, anchor="mm")
    for i, r in enumerate(rows, start=1):
        d.rounded_rectangle([PAD, y, W - PAD, y + row_h - 8], radius=12, fill=PANEL if i % 2 else PANEL_ALT)
        cy = y + (row_h - 8) / 2
        d.text((PAD + 32, cy), str(i), font=rf, fill=medal.get(i, MUTED), anchor="mm")
        d.text((PAD + 110, cy), r["nickname"], font=nf, fill=TEXT, anchor="lm")
        d.text((850, cy), f"{r['wins']} - {r['losses']}", font=vf, fill=TEXT, anchor="mm")
        pcol = LOSS if r["points"] < 0 else medal.get(i, TEXT)
        d.text((W - PAD - 24, cy), str(r["points"]), font=pf, fill=pcol, anchor="rm")
        y += row_h
    if extra:
        d.text((W / 2, y + 22), f"…e altri {extra} giocatori · usa /rank per la tua posizione",
               font=_font("Inter-Medium.otf", 24), fill=MUTED, anchor="mm")
    ff = _font("Inter-Medium.otf", 20)
    rule = "Solo full stack" if min_stack >= 5 else ("Conta ogni partita" if min_stack <= 1 else f"Almeno {min_stack} insieme")
    d.text((PAD, h - PAD - 10), f"{rule} · vittoria +15 · sconfitta −9", font=ff, fill=MUTED, anchor="lm")
    d.rectangle([W - PAD - 60, h - PAD - 13, W - PAD, h - PAD - 7], fill=GOLD)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf
