"""Configura il login FACEIT nel file .env.

Uso:  python3 configura.py
Chiede Client ID, Client Secret e indirizzo pubblico, sostituisce le righe vecchie
e lascia intatto il resto del file (token Discord, chiave FACEIT, ecc.).
"""
from pathlib import Path

ENV = Path(__file__).with_name(".env")
KEYS = ["FACEIT_CLIENT_ID", "FACEIT_CLIENT_SECRET", "PUBLIC_URL", "WEB_PORT"]

lines = ENV.read_text().splitlines() if ENV.exists() else []
current = dict(l.split("=", 1) for l in lines if "=" in l and not l.startswith("#"))

print("Configurazione login FACEIT. Premi Invio per lasciare il valore attuale.\n")


def ask(key, label, default=""):
    old = current.get(key, default)
    shown = (old[:4] + "…") if old and key != "PUBLIC_URL" else old
    val = input(f"{label} [{shown or 'vuoto'}]: ").strip()
    return val or old


new = {
    "FACEIT_CLIENT_ID": ask("FACEIT_CLIENT_ID", "Client ID"),
    "FACEIT_CLIENT_SECRET": ask("FACEIT_CLIENT_SECRET", "Client Secret"),
    "PUBLIC_URL": ask("PUBLIC_URL", "Indirizzo pubblico", "https://pi.tailc904d0.ts.net").rstrip("/"),
    "WEB_PORT": current.get("WEB_PORT", "8080"),
}

kept = [l for l in lines if l.split("=", 1)[0].strip() not in KEYS]
kept += [f"{k}={v}" for k, v in new.items() if v]
ENV.write_text("\n".join(kept) + "\n")
ENV.chmod(0o600)

print("\n✅ Salvato. Controlla che su App Studio la Redirect URI sia esattamente:")
print(f"   {new['PUBLIC_URL']}/faceit/callback")
print("Poi riavvia il bot:  sudo systemctl restart faceit-bot")
