# APL Bot

Bot Discord per **APL – Albanian Pro League**, la community albanese di CS2 su FACEIT (tutto ciò che vedono i membri è in albanese; nato come IPL, italiano): verifica con login FACEIT, referto di ogni partita, league mensile (+15 vittoria, −9 sconfitta), classifiche che si aggiornano da sole, scout, controllo smurf e ban.

## Installazione sul Raspberry Pi

```bash
cd ~
gh repo clone astraswiss/faceitbot faceit-bot
cd faceit-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env        # inserisci le chiavi
.venv/bin/python bot.py   # prova: deve scrivere "Online as ..."
```

Sempre acceso (anche dopo un riavvio):

```bash
sed -i "s#User=pi#User=$USER#; s#/home/pi#$HOME#g" faceit-bot.service
sudo cp faceit-bot.service /etc/systemd/system/
sudo systemctl enable --now faceit-bot
journalctl -u faceit-bot -f      # log
```

## Login con FACEIT (obbligatorio)

L'unico modo per collegare un account è il login ufficiale FACEIT. Nel file `.env`:

```
FACEIT_CLIENT_ID=...
FACEIT_CLIENT_SECRET=...   # solo se FACEIT ne mostra uno: i client PKCE possono non averlo
PUBLIC_URL=https://indirizzo-pubblico
WEB_PORT=8080
```

1. Rendi il Pi raggiungibile in HTTPS, per esempio con Tailscale Funnel: `sudo tailscale funnel --bg 8080`. L'indirizzo che stampa (`https://<pi>.<tailnet>.ts.net`) è `PUBLIC_URL`.
2. FACEIT App Studio → la tua app → OAuth2: crea consent screen e client, Redirect URL = `PUBLIC_URL/faceit/callback`, copia Client ID e Secret nel `.env`.
3. Riavvia il bot. Prova: `curl PUBLIC_URL/health` deve rispondere `ok`.

Dopo il login il membro riceve il ruolo ✅ Anëtar, il suo account FACEIT viene collegato, il nome nel server diventa il suo nickname FACEIT e riceve il ruolo del suo livello.

## Comandi

- `/rindertoserverin emri:APL` (admin, il bot deve avere Amministratore ed essere in cima ai ruoli): **cancella tutti i canali** e ricrea il server: ruoli (Themelues, Staf, Anëtar, livelli FACEIT), verifica all'ingresso, canali in cui scrive solo lo staff o solo il bot, liga, premi, partite, classifiche. I collegamenti e i punti restano salvati.
- `/sinkronizo` (admin): crea stanze e ruoli mancanti da `server_layout.py` e sistema i permessi, **senza cancellare niente**. Succede anche da solo a ogni avvio del bot.
- `/lidh`: link personale per il login FACEIT
- `/shkeput [anetari]`: scollega (il fondatore può scollegare altri)
- `/fundit`: referto della tua ultima partita
- `/rank [anetari]`: posizione in liga ed elo, tua o di un altro membro (risposta privata)
- `/scout [linku]`: analisi degli avversari prima del veto; senza link trova da solo la tua partita in corso
- `/liga`: classifica del mese
- `/pike anetari pike arsyeja` (solo fondatore): correzioni della liga, registrate in #staff-chat

## Come funziona

- Il bot controlla le partite nuove ogni 2 minuti e pubblica il referto in #ndeshjet.
- Ogni partita di un membro verificato vale **+15** se vinta, **−9** se persa, senza mai scendere sotto lo 0. Il 1° del mese il bot annuncia i primi 3 in #cmimet e la league riparte da zero.
- **SMURF?** compare solo se tutte queste condizioni sono vere: al massimo 100 partite FACEIT, livello 8+, almeno 60% di vittorie, K/D medio almeno 1.30 e K/D almeno 1.40 in quella partita.
- Ogni 6 ore il bot ricontrolla gli avversari degli ultimi 14 giorni e annuncia chi ha ricevuto un nuovo ban da FACEIT.

## Sviluppo

Vedi `CLAUDE.md`: struttura, regole del progetto, come aggiungere stanze, come provare (`bash tests/run_all.sh`) e come lavorare da VS Code via Remote-SSH sul Pi.

## Aggiornamento automatico

```bash
(crontab -l 2>/dev/null; echo "*/2 * * * * $HOME/faceit-bot/update.sh >> $HOME/faceit-bot/update.log 2>&1") | crontab -
```

## Affidabilità

- Richieste a FACEIT limitate a 8 al secondo, con nuovi tentativi automatici se FACEIT risponde "troppe richieste" o ha problemi.
- Backup del database ogni giorno in `backups/`, tenuti 14 giorni.
- Chi esce dal server sparisce dalle classifiche (i dati restano se rientra). Serve **Server Members Intent** attivo nel Developer Portal → Bot, poi `MEMBERS_INTENT=1` nel `.env` (senza, il bot funziona ma non sa chi è uscito).
