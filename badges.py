"""Badges for special moments, computed from the FACEIT match stats."""

# (label, color) — color is RGB used on the card
ACE = ("ACE", (255, 85, 0))
K4 = ("4K", (155, 89, 182))
CLUTCH = ("1v2", (52, 152, 219))
KNIFE = ("COLTELLO", (26, 188, 156))
ZEUS = ("ZEUS", (130, 224, 255))
ENTRY = ("ENTRY", (46, 204, 113))
FLASH = ("FLASH", (236, 238, 243))


def badges_for(player: dict, everyone: list[dict]) -> list[tuple[str, tuple]]:
    """Badges for one player, most impressive first. `everyone` = all 10 players of the match."""
    out = []
    if player["k5"]:
        out.append((ACE[0] if player["k5"] == 1 else f"ACE x{player['k5']}", ACE[1]))
    if player["k4"]:
        out.append((K4[0] if player["k4"] == 1 else f"4K x{player['k4']}", K4[1]))
    if player["clutch_1v2"]:
        out.append((CLUTCH[0] if player["clutch_1v2"] == 1 else f"1v2 x{player['clutch_1v2']}", CLUTCH[1]))
    if player["knife"]:
        out.append(KNIFE)
    if player["zeus"]:
        out.append(ZEUS)
    # Best in the whole match (all 10 players), with a minimum so it means something
    top_entry = max(p["first_kills"] for p in everyone)
    if player["first_kills"] == top_entry and top_entry >= 4:
        out.append(ENTRY)
    top_flash = max(p["flashed"] for p in everyone)
    if player["flashed"] == top_flash and top_flash >= 8:
        out.append(FLASH)
    return out
