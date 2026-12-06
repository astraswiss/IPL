"""Renders the match report as a PNG image."""
import io
import os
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


_ICON = Path(__file__).parent / "assets" / "faceit_icon.png"
_icon_cache = {}


def _faceit_mark(img, x: int, cy: int, size: int) -> int:
    """Paste the small FACEIT icon at (x, centre y); returns the x where text can start."""
    if not _ICON.exists():
        return x
    if size not in _icon_cache:
        _icon_cache[size] = Image.open(_ICON).convert("RGBA").resize((size, size), Image.LANCZOS)
    icon = _icon_cache[size]
    img.paste(icon, (int(x), int(cy - size / 2)), icon)
    return x + size + 8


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
    """APL-style match report. match: {map, score, won, league (points or None)}; teams: [{score, players}] with our team first.
    Players: nickname/kills/deaths/assists/kd/adr/hs, optional badges and linked=True."""
    row_h, team_h, head_h = 68, 58, 280
    n_rows = sum(len(t["players"]) for t in teams)
    h = head_h + 50 + team_h * len(teams) + row_h * n_rows + 18 * (len(teams) - 1) + 120
    img = Image.new("RGB", (W, h), B_BG)
    d = ImageDraw.Draw(img)
    accent = B_GREEN if match["won"] else LOSS

    # Header: stripes, APL, result, map, big score
    for x in range(760, W + 400, 46):
        d.line([(x, 250), (x + 160, 0)], fill=B_PANEL, width=14)
    d.text((PAD, 66), "APL", font=_bs(48), fill=B_ACCENT, anchor="lm")
    d.text((PAD - 4, 160), "FITORE" if match["won"] else "HUMBJE", font=_bs(124), fill=accent, anchor="lm")
    mf = _bs(36)
    d.text((PAD, 242), match["map"].upper(), font=mf, fill=B_MUTED, anchor="lm")
    if match.get("league") is not None:                     # league points of our team
        lx = PAD + d.textlength(match["map"].upper(), font=mf) + 22
        label = f"{match['league']:+d} PIKË LIGE".replace("-", "−")
        lw = d.textlength(label, font=_bs(28)) + 32
        d.rounded_rectangle([lx, 242 - 22, lx + lw, 242 + 22], radius=11, fill=accent)
        d.text((lx + lw / 2, 242), label, font=_bs(28), fill=B_BG, anchor="mm")
    score = match["score"].replace(" ", "").replace("/", " : ")
    d.text((W - PAD, 160), score, font=_bs(140), fill=B_TEXT, anchor="rm")

    # Column headers
    xs = {"kda": 660, "kd": 830, "adr": 960, "hs": 1085}
    y = head_h + 8
    hf = _bs(24)
    d.text((PAD + 24, y), "LOJTARI", font=hf, fill=B_MUTED, anchor="la")
    for label, key in [("K / D / A", "kda"), ("K/D", "kd"), ("ADR", "adr"), ("HS%", "hs")]:
        d.text((xs[key], y), label, font=hf, fill=B_MUTED, anchor="ma")
    y += 42

    nf = _font("Inter-SemiBold.otf", 29)
    vf = _bs(36)
    bf = _bs(20)
    for ti, team in enumerate(teams):
        ours = ti == 0
        team_won = match["won"] if ours else not match["won"]
        tcol = B_GREEN if team_won else LOSS
        label = "SKUADRA JOTE" if ours else "KUNDËRSHTARËT"
        d.rectangle([PAD, y + 15, PAD + 6, y + team_h - 15], fill=tcol)
        d.text((PAD + 20, y + team_h / 2), f"{label}  ·  {team['score']}", font=_bs(30), fill=tcol, anchor="lm")
        y += team_h
        for p in team["players"]:
            linked = p.get("linked")
            d.rounded_rectangle([PAD, y, W - PAD, y + row_h - 10], radius=14,
                                fill=B_PANEL2 if linked else B_PANEL)
            if linked:
                d.rounded_rectangle([PAD, y, PAD + 7, y + row_h - 10], radius=3, fill=B_ACCENT)
            cy = y + (row_h - 10) / 2
            name = p["nickname"]
            name_x = PAD + 26
            d.text((name_x, cy), name, font=nf, fill=B_TEXT if linked else (190, 210, 198), anchor="lm")
            tags = [("MVP", GOLD)] if mvp_nick and name == mvp_nick else []
            tags += p.get("badges", [])
            nx = name_x + d.textlength(name, font=nf) + 14
            limit = xs["kda"] - 105  # keep clear of the K/D/A column
            for blabel, color in tags:
                bw = d.textlength(blabel, font=bf) + 18
                if nx + bw > limit:
                    break
                d.rounded_rectangle([nx, cy - 14, nx + bw, cy + 14], radius=7, fill=color)
                d.text((nx + bw / 2, cy), blabel, font=bf, fill=B_BG, anchor="mm")
                nx += bw + 7
            kd = p["kd"]
            values = [
                (f"{p['kills']} / {p['deaths']} / {p['assists']}", xs["kda"], B_TEXT),
                (f"{kd:.2f}", xs["kd"], B_GREEN if kd >= 1.2 else (LOSS if kd < 0.8 else B_TEXT)),
                (f"{p['adr']:.0f}", xs["adr"], B_TEXT),
                (f"{p['hs']}%", xs["hs"], B_TEXT),
            ]
            for text, x, color in values:
                d.text((x, cy), text, font=vf, fill=color, anchor="mm")
            y += row_h
        y += 18

    # Footer
    fx = _faceit_mark(img, PAD, h - 50, 28)
    d.text((fx, h - 50), "FACEIT · CS2", font=_font("Inter-Medium.otf", 22), fill=B_MUTED, anchor="lm")
    d.rectangle([0, h - 10, W, h], fill=accent)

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


# --- Board images in the APL brand (same look as the channel banners) ---
B_BG = (20, 8, 10)          # red so dark it is almost black
B_PANEL = (38, 14, 17)
B_PANEL2 = (50, 18, 22)
B_ACCENT = (230, 57, 70)     # APL red: brand colour (titles, bars, highlights)
B_GREEN = (46, 229, 157)     # "good" (win, high K/D, PICK): kept green so it reads at a glance
B_TEXT = (245, 234, 235)
B_MUTED = (168, 128, 132)
B_FONT = os.path.join(FONTS, "BigShouldersDisplay.ttf")


def _bs(size):
    f = ImageFont.truetype(B_FONT, max(1, int(size)))
    f.set_variation_by_name("Black")
    return f


def _board(title: str, subtitle: str, cols: list[tuple[str, int, str]], rows: list[dict], draw_row,
           footer: str, empty: str) -> io.BytesIO:
    """Shared branded board. cols: (label, x, anchor). draw_row(d, rank, row, cy) draws one row."""
    row_h, head_h = 76, 300
    extra = max(len(rows) - TOP_N, 0)
    rows = rows[:TOP_N]
    h = head_h + 50 + row_h * max(len(rows), 1) + (64 if extra else 0) + 190
    img = Image.new("RGB", (W, h), B_BG)
    d = ImageDraw.Draw(img)
    for x in range(760, W + 400, 46):                       # banner stripes, top right
        d.line([(x, 260), (x + 170, 0)], fill=B_PANEL, width=14)
    d.text((PAD, 70), "APL", font=_bs(48), fill=B_ACCENT, anchor="lm")
    d.text((PAD - 4, 165), title, font=_bs(130), fill=B_TEXT, anchor="lm")
    d.text((PAD, 250), subtitle, font=_font("Inter-SemiBold.otf", 30), fill=B_ACCENT, anchor="lm")
    y = head_h + 10
    hf = _bs(26)
    for label, x, anchor in cols:
        d.text((x, y), label, font=hf, fill=B_MUTED, anchor=anchor)
    y += 40
    if not rows:
        d.text((W / 2, y + 36), empty, font=_font("Inter-Medium.otf", 30), fill=B_MUTED, anchor="mm")
    for i, r in enumerate(rows, start=1):
        top3 = i <= 3
        d.rounded_rectangle([PAD, y, W - PAD, y + row_h - 10], radius=16, fill=B_PANEL2 if top3 else B_PANEL,
                            outline=B_ACCENT if i == 1 else None, width=3 if i == 1 else 0)
        draw_row(d, i, r, y + (row_h - 10) / 2)
        y += row_h
    if extra:
        d.text((W / 2, y + 26), f"…dhe {extra} lojtarë të tjerë", font=_font("Inter-Medium.otf", 26),
               fill=B_MUTED, anchor="mm")
    # call to action, always under the table
    cta_y = h - 128
    d.rounded_rectangle([PAD, cta_y - 34, W - PAD, cta_y + 34], radius=34, fill=B_PANEL2)
    d.text((W / 2, cta_y), "Shkruaj /rank për të parë pozicionin tënd",
           font=_font("Inter-SemiBold.otf", 26), fill=B_ACCENT, anchor="mm")
    fx = _faceit_mark(img, PAD, h - 50, 28)
    d.text((fx, h - 50), footer, font=_font("Inter-Medium.otf", 22), fill=B_MUTED, anchor="lm")
    d.rectangle([0, h - 10, W, h], fill=B_ACCENT)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


B_MEDAL = {1: GOLD, 2: (192, 198, 210), 3: (205, 127, 50)}


def render_leaderboard(title: str, rows: list[dict], updated: str) -> io.BytesIO:
    """rows: [{nickname, level, elo}] sorted by elo, highest first."""
    def row(d, i, r, cy):
        d.text((PAD + 40, cy), str(i), font=_bs(46), fill=B_MEDAL.get(i, B_MUTED), anchor="mm")
        d.text((PAD + 110, cy), r["nickname"], font=_font("Inter-SemiBold.otf", 32), fill=B_TEXT, anchor="lm")
        lvl = r.get("level") or 0
        col = LEVEL_RGB.get(lvl, B_MUTED)
        d.ellipse([860 - 25, cy - 25, 860 + 25, cy + 25], outline=col, width=4)
        d.text((860, cy), str(lvl or "-"), font=_bs(30), fill=col, anchor="mm")
        d.text((W - PAD - 28, cy), f"{r.get('elo') or '-'}", font=_bs(46), fill=B_ACCENT, anchor="rm")
    return _board("RENDITJA ELO", f"Elo FACEIT i anëtarëve të {title}", [
        ("#", PAD + 40, "ma"), ("LOJTARI", PAD + 110, "la"), ("NIVELI", 860, "ma"), ("ELO", W - PAD - 28, "ra"),
    ], rows, row, f"FACEIT · CS2 · përditësuar më {updated}", "Ende asnjë lojtar i verifikuar")


def render_league(title: str, month_label: str, rows: list[dict], min_stack: int = 1) -> io.BytesIO:
    """rows: [{nickname, points, wins, losses}] sorted, best first."""
    def row(d, i, r, cy):
        d.text((PAD + 40, cy), str(i), font=_bs(46), fill=B_MEDAL.get(i, B_MUTED), anchor="mm")
        d.text((PAD + 110, cy), r["nickname"], font=_font("Inter-SemiBold.otf", 32), fill=B_TEXT, anchor="lm")
        d.text((830, cy), f"{r['wins']} - {r['losses']}", font=_bs(40), fill=B_TEXT, anchor="mm")
        pcol = LOSS if r["points"] < 0 else B_ACCENT
        d.text((W - PAD - 28, cy), str(r["points"]), font=_bs(50), fill=pcol, anchor="rm")
    rule = "Vetëm full stack" if min_stack >= 5 else ("Numërohet çdo ndeshje" if min_stack <= 1 else f"Të paktën {min_stack} bashkë")
    return _board("LIGA", f"{month_label.capitalize()} · +15 fitore · −9 humbje", [
        ("#", PAD + 40, "ma"), ("LOJTARI", PAD + 110, "la"), ("F - H", 830, "ma"), ("PIKË", W - PAD - 28, "ra"),
    ], rows, row, f"{rule} · më 1 të muajit rifillon nga zero", "Ende asnjë ndeshje këtë muaj")


# --- /scout image -------------------------------------------------------------

def _fit(d, text: str, font, max_w: int) -> str:
    if d.textlength(text, font=font) <= max_w:
        return text
    while text and d.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return text + "…"


def _grade(v, good, bad):
    if v is None:
        return B_MUTED
    if v >= good:
        return B_GREEN
    if v <= bad:
        return LOSS
    return B_TEXT


def render_scout(title: str, subtitle: str, players: list[dict], maps: list[tuple],
                 ban: list[str], pick: list[str], tips: list[str], party_of: dict[str, str]) -> io.BytesIO:
    """players: scout.scout_player dicts (sorted); maps: scout.team_maps rows;
    party_of: nickname -> group letter for players who queue together."""
    head_h, row_h = 290, 96
    maps = maps[:7]
    map_h = 70 + 58 * max(len(maps), 1)
    tips_h = (70 + 46 * len(tips)) if tips else 0
    h = head_h + 74 + row_h * len(players) + 30 + map_h + tips_h + 110
    img = Image.new("RGB", (W, h), B_BG)
    d = ImageDraw.Draw(img)
    for x in range(760, W + 400, 46):
        d.line([(x, 250), (x + 160, 0)], fill=B_PANEL, width=14)
    d.text((PAD, 66), "APL", font=_bs(48), fill=B_ACCENT, anchor="lm")
    d.text((PAD - 4, 160), title, font=_bs(124), fill=B_TEXT, anchor="lm")
    d.text((PAD, 242), subtitle, font=_font("Inter-SemiBold.otf", 28), fill=B_ACCENT, anchor="lm")

    # player table
    X = {"liv": 470, "elo": 565, "par": 665, "vit": 765, "kd": 855, "adr": 945, "hs": 1025, "form": 1064}
    y = head_h + 6
    sf = _font("Inter-Medium.otf", 18)
    d.text(((X["vit"] + W - PAD) / 2, y), "20 NDESHJET E FUNDIT", font=sf, fill=B_MUTED, anchor="ma")
    d.line([(X["vit"] - 40, y + 26), (W - PAD, y + 26)], fill=B_PANEL2, width=2)
    y += 36
    hf = _bs(24)
    for label, x in [("LOJTARI", PAD + 24), ("NIV", X["liv"]), ("ELO", X["elo"]), ("NDESHJE", X["par"]),
                     ("FIT%", X["vit"]), ("K/D", X["kd"]), ("ADR", X["adr"]), ("HS%", X["hs"]),
                     ("FORMA", X["form"] + 41)]:
        d.text((x, y), label, font=hf, fill=B_MUTED, anchor="la" if label == "LOJTARI" else "ma")
    y += 38
    nf, mf, num = _font("Inter-SemiBold.otf", 30), _font("Inter-Medium.otf", 20), _bs(36)
    for p in players:
        r = p.get("recent") or {}
        d.rounded_rectangle([PAD, y, W - PAD, y + row_h - 10], radius=16, fill=B_PANEL,
                            outline=LOSS if p.get("smurf") else None, width=3 if p.get("smurf") else 0)
        cy = y + 32
        x = PAD + 24
        tag = party_of.get(p["nickname"])
        if tag:
            d.rounded_rectangle([x, cy - 15, x + 30, cy + 15], radius=8, fill=GOLD)
            d.text((x + 15, cy), tag, font=_bs(24), fill=B_BG, anchor="mm")
            x += 42
        name_max = X["liv"] - 40 - x - (96 if p.get("smurf") else 0)
        name = _fit(d, p["nickname"], nf, name_max)
        d.text((x, cy), name, font=nf, fill=B_TEXT, anchor="lm")
        if p.get("smurf"):
            sx = x + d.textlength(name, font=nf) + 12
            d.rounded_rectangle([sx, cy - 14, sx + 84, cy + 14], radius=7, fill=LOSS)
            d.text((sx + 42, cy), "SMURF?", font=_bs(20), fill=TEXT, anchor="mm")
        bw = []
        best, worst = p.get("_best"), p.get("_worst")
        if best:
            bw.append(f"▲ {best[0]} {best[1]['winrate']:.0f}%")
        if worst:
            bw.append(f"▼ {worst[0]} {worst[1]['winrate']:.0f}%")
        if bw:
            d.text((PAD + 24, y + 66), "   ".join(bw), font=mf, fill=B_MUTED, anchor="lm")
        mid = y + (row_h - 10) / 2
        lvl = p.get("level") or 0
        col = LEVEL_RGB.get(lvl, B_MUTED)
        d.ellipse([X["liv"] - 22, mid - 22, X["liv"] + 22, mid + 22], outline=col, width=4)
        d.text((X["liv"], mid), str(lvl or "-"), font=_bs(28), fill=col, anchor="mm")
        d.text((X["elo"], mid), str(p.get("elo") or "-"), font=num, fill=B_TEXT, anchor="mm")
        d.text((X["par"], mid), str(p.get("matches") or "-"), font=num,
               fill=LOSS if (p.get("matches") or 0) < 100 else B_TEXT, anchor="mm")
        wr, kd = r.get("winrate", p.get("winrate")), r.get("kd", p.get("kd"))
        adr, hs = r.get("adr"), r.get("hs", p.get("hs"))
        d.text((X["vit"], mid), f"{wr:.0f}" if wr is not None else "-", font=num, fill=_grade(wr, 58, 42), anchor="mm")
        d.text((X["kd"], mid), f"{kd:.2f}" if kd else "-", font=num, fill=_grade(kd, 1.2, 0.85), anchor="mm")
        d.text((X["adr"], mid), f"{adr:.0f}" if adr else "-", font=num, fill=_grade(adr, 90, 65), anchor="mm")
        d.text((X["hs"], mid), f"{hs:.0f}" if hs else "-", font=num, fill=B_TEXT, anchor="mm")
        fx = X["form"]
        for w in (p.get("form") or [])[:5]:
            d.rounded_rectangle([fx, mid - 9, fx + 14, mid + 9], radius=3, fill=B_GREEN if w else LOSS)
            fx += 17
        y += row_h

    # maps
    y += 20
    d.text((PAD, y + 20), "HARTAT E SKUADRËS", font=_bs(36), fill=B_TEXT, anchor="lm")
    d.text((W - PAD, y + 20), "fitore në karrierë · ndeshje në 20 të fundit", font=_font("Inter-Medium.otf", 20),
           fill=B_MUTED, anchor="rm")
    y += 58
    if not maps:
        d.text((PAD, y + 20), "Të dhënat e hartave nuk janë të disponueshme", font=_font("Inter-Medium.otf", 24), fill=B_MUTED, anchor="lm")
    bar_x0, bar_x1 = PAD + 190, W - PAD - 360
    for name, n, wr, rec in maps:
        cy = y + 22
        d.text((PAD + 10, cy), name.upper(), font=_bs(32), fill=B_TEXT, anchor="lm")
        d.rounded_rectangle([bar_x0, cy - 9, bar_x1, cy + 9], radius=9, fill=B_PANEL)
        fill_w = max(18, (bar_x1 - bar_x0) * min(wr, 100) / 100)
        d.rounded_rectangle([bar_x0, cy - 9, bar_x0 + fill_w, cy + 9], radius=9, fill=_grade(wr, 55, 45))
        d.text((bar_x1 + 20, cy), f"{wr:.0f}%", font=_bs(32), fill=B_TEXT, anchor="lm")
        d.text((bar_x1 + 100, cy), f"{rec} së fundi", font=_font("Inter-Medium.otf", 22), fill=B_MUTED, anchor="lm")
        tag = "BAN" if name in ban else ("PICK" if name in pick else None)
        if tag:
            tcol = LOSS if tag == "BAN" else B_GREEN
            d.rounded_rectangle([W - PAD - 100, cy - 18, W - PAD, cy + 18], radius=9, fill=tcol)
            d.text((W - PAD - 50, cy), tag, font=_bs(26), fill=B_BG if tag == "PICK" else TEXT, anchor="mm")
        y += 58

    # tips
    if tips:
        y += 20
        d.text((PAD, y + 20), "PËR T'U DITUR", font=_bs(36), fill=B_TEXT, anchor="lm")
        y += 58
        tf = _font("Inter-Medium.otf", 25)
        for t in tips:
            d.ellipse([PAD + 6, y + 9, PAD + 16, y + 19], fill=B_ACCENT)
            d.text((PAD + 32, y + 14), _fit(d, t, tf, W - 2 * PAD - 40), font=tf, fill=B_TEXT, anchor="lm")
            y += 46

    fx = _faceit_mark(img, PAD, h - 50, 28)
    d.text((fx, h - 50), "FACEIT · CS2 · BAN = hartat e tyre më të mira, PICK = më të dobëtat",
           font=_font("Inter-Medium.otf", 22), fill=B_MUTED, anchor="lm")
    d.rectangle([0, h - 10, W, h], fill=B_ACCENT)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf


# --- #premi image -------------------------------------------------------------

SILVER = (192, 198, 210)
BRONZE = (205, 127, 50)


def render_prizes(month_label: str, days_left: int, prizes: list[dict], rows: list[dict],
                  pictures: dict | None = None, rules: list[str] | None = None) -> io.BytesIO:
    """Podium of the month's prizes. prizes: [{place, weapon, skin, wear}] (places 1-3);
    rows: league rows (best first) to show who would win right now; pictures: place -> RGBA image."""
    pictures = pictures or {}
    podium = sorted((p for p in prizes if p["place"] <= 3), key=lambda p: p["place"])
    medal = {1: GOLD, 2: SILVER, 3: BRONZE}
    head_h = 290
    col_w, gap = 344, 20
    card_h = 520
    lift = {1: 0, 2: 50, 3: 80}                       # podium effect: 1st highest
    top = head_h + 24
    rules = rules or []
    rule_font = _font("Inter-Medium.otf", 25)
    rules_h = (90 + 50 * len(rules) + 30) if rules else 0
    h = top + card_h + max(lift.values()) + 40 + rules_h + 90
    img = Image.new("RGB", (W, h), B_BG)
    d = ImageDraw.Draw(img)
    for x in range(760, W + 400, 46):
        d.line([(x, 250), (x + 160, 0)], fill=B_PANEL, width=14)
    d.text((PAD, 66), "APL", font=_bs(48), fill=B_ACCENT, anchor="lm")
    d.text((PAD - 4, 160), "ÇMIMET", font=_bs(124), fill=B_TEXT, anchor="lm")
    left = ("dita e fundit!" if days_left <= 0 else "mbaron nesër" if days_left == 1
            else f"mbaron pas {days_left} ditësh")
    d.text((PAD, 242), f"Liga e {month_label} · {left}", font=_font("Inter-SemiBold.otf", 30),
           fill=B_ACCENT, anchor="lm")

    xs = {2: PAD, 1: PAD + col_w + gap, 3: PAD + 2 * (col_w + gap)}
    hold_font = _font("Inter-SemiBold.otf", 22)
    for p in podium:
        n = p["place"]
        col = medal[n]
        x0, y0 = xs[n], top + lift[n]
        x1, y1 = x0 + col_w, y0 + card_h
        cx = (x0 + x1) / 2
        d.rounded_rectangle([x0, y0, x1, y1], radius=20, fill=B_PANEL2 if n == 1 else B_PANEL,
                            outline=col, width=4 if n == 1 else 2)
        d.text((cx, y0 + 58), f"#{n}", font=_bs(76), fill=col, anchor="mm")
        # picture area
        box_y, box_h = y0 + 110, 170
        pic = pictures.get(n)
        if pic is not None:
            pic = pic.copy()
            bb = pic.getbbox()
            if bb:
                pic = pic.crop(bb)
            pic.thumbnail((col_w - 40, box_h), Image.LANCZOS)
            img.paste(pic, (int(cx - pic.width / 2), int(box_y + (box_h - pic.height) / 2)), pic)
        ty = box_y + box_h + 28
        d.text((cx, ty), p["weapon"].upper(), font=_bs(28), fill=B_MUTED, anchor="mm")
        d.text((cx, ty + 42), _fit(d, p["skin"].upper(), _bs(44), col_w - 30), font=_bs(44), fill=col, anchor="mm")
        d.text((cx, ty + 84), p["wear"], font=_font("Inter-Medium.otf", 22), fill=B_MUTED, anchor="mm")
        # who would win it right now
        hy = y1 - 44
        d.rounded_rectangle([x0 + 18, hy - 24, x1 - 18, hy + 24], radius=24, fill=B_BG)
        if len(rows) >= n:
            r = rows[n - 1]
            who, wcol = f"{r['nickname']} · {r['points']} pt", B_ACCENT
        else:
            who, wcol = "vend i lirë", B_MUTED
        d.text((cx, hy), _fit(d, who, hold_font, col_w - 70), font=hold_font, fill=wcol, anchor="mm")

    if rules:
        ry = top + card_h + max(lift.values()) + 40
        d.rounded_rectangle([PAD, ry, W - PAD, ry + rules_h], radius=20, fill=B_PANEL)
        d.text((PAD + 32, ry + 48), "SI FUNKSIONON", font=_bs(38), fill=B_TEXT, anchor="lm")
        ly = ry + 106
        for line in rules:
            d.ellipse([PAD + 34, ly - 6, PAD + 46, ly + 6], fill=B_ACCENT)
            d.text((PAD + 64, ly), _fit(d, line, rule_font, W - 2 * PAD - 96), font=rule_font, fill=B_TEXT, anchor="lm")
            ly += 50

    fx = _faceit_mark(img, PAD, h - 50, 28)
    d.text((fx, h - 50), "FACEIT · CS2 · përditësohet vetë", font=_font("Inter-Medium.otf", 22),
           fill=B_MUTED, anchor="lm")
    d.rectangle([0, h - 10, W, h], fill=B_ACCENT)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf
