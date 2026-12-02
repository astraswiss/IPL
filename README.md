# FACEIT Bot

Dopo ogni partita FACEIT CS2 dei membri collegati, pubblica nel server un referto con risultato, stats e MVP.

## Installazione sul Raspberry Pi

```bash
cd ~
git clone https://github.com/astraswiss/faceitbot.git faceit-bot
cd faceit-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env        # incolla DISCORD_TOKEN e FACEIT_API_KEY
.venv/bin/python bot.py   # prova: deve scrivere "Online come ..."
```

Per tenerlo sempre acceso (anche dopo un riavvio):

```bash
# se il tuo utente non è "pi", cambia User e i percorsi nel file
sudo cp faceit-bot.service /etc/systemd/system/
sudo systemctl enable --now faceit-bot
journalctl -u faceit-bot -f      # log
```

## Uso su Discord

- `/canale` (admin) nel canale dove vuoi i referti
- `/setup` (admin) pubblica il messaggio con il pulsante "Collega FACEIT"
- `/link tuonick` oppure il pulsante: ognuno collega il suo account
- `/unlink` scollega (gli admin: `/unlink @utente`)
- `/ultima` referto immediato dell'ultima partita (per provare)

Il bot controlla le nuove partite ogni 3 minuti (`POLL_SECONDS`).
