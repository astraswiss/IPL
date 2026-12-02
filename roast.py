"""Picks the MVP and the 'worst' player, and writes the roast (AI or templates)."""
import random

TEMPLATES = [
    "{n} con {k} kill in {r} round. Stava guardando Netflix sul secondo monitor?",
    "{n}: {adr:.0f} di ADR. Più che giocare, faceva da spettatore con il miglior posto in prima fila.",
    "{n} ha fatto {d} morti. Il respawn non c'è, qualcuno glielo dica.",
    "{n} con K/D {kd:.2f}. Il crosshair era decorativo, vero?",
    "{n}: {k} kill. Le granate le ha lanciate tutte sui compagni, almeno spero.",
]


def score(p: dict) -> float:
    return p["adr"] + p["kd"] * 30 + p["mvps"] * 3


def pick_mvp_and_worst(players: list[dict]) -> tuple[dict, dict | None]:
    ranked = sorted(players, key=score, reverse=True)
    mvp = ranked[0]
    worst = ranked[-1] if len(ranked) > 1 else None
    return mvp, worst


def template_roast(p: dict, rounds: int) -> str:
    return random.choice(TEMPLATES).format(
        n=p["nickname"], k=p["kills"], d=p["deaths"], kd=p["kd"], adr=p["adr"], r=rounds or "?"
    )


async def make_roast(p: dict, rounds: int, won: bool, map_name: str, api_key: str | None) -> str:
    if not api_key:
        return template_roast(p, rounds)
    try:
        from anthropic import AsyncAnthropic

        client = AsyncAnthropic(api_key=api_key)
        prompt = (
            "Scrivi UNA frase (max 25 parole) in italiano che prende in giro in modo amichevole "
            "un giocatore di CS2 per la sua prestazione. Ironico, da amici, niente insulti pesanti, "
            "niente riferimenti a famiglia, aspetto o identità. Solo la frase, senza virgolette.\n"
            f"Giocatore: {p['nickname']} | Mappa: {map_name} | Partita {'vinta' if won else 'persa'} | "
            f"Round: {rounds} | Kill {p['kills']} Morti {p['deaths']} Assist {p['assists']} | "
            f"K/D {p['kd']:.2f} | ADR {p['adr']:.0f} | HS {p['hs']}%"
        )
        msg = await client.messages.create(
            model="claude-haiku-5-5", max_tokens=80, messages=[{"role": "user", "content": prompt}]
        )
        text = msg.content[0].text.strip()
        return text or template_roast(p, rounds)
    except Exception:
        return template_roast(p, rounds)
