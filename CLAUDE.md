# APL bot: istruzioni per Claude Code

Bot Discord della community **APL – Albanian Pro League** (CS2 su FACEIT). Nato come IPL (italiano), dal 6 dicembre 2026 è tutto albanese: il server italiano viene chiuso. Gira su un Raspberry Pi 5 come servizio systemd `faceit-bot`, in `~/faceit-bot`, con Python 3 e un venv in `.venv`.

## Regole del progetto (non negoziabili)

- **Tutto ciò che vede l'utente è in albanese**: messaggi, comandi, descrizioni, immagini, pagine web. Il codice e i commenti restano in inglese; il proprietario parla italiano, quindi le spiegazioni a lui (e questo file) restano in italiano. Gergo di CS ammesso (ACE, ENTRY, K/D…). Le traduzioni le può controllare il proprietario (è albanese).
- **Un account FACEIT si collega solo con il login ufficiale FACEIT (OAuth2 + PKCE)**, mai scrivendo un nickname. Non reintrodurre `/link nickname` o simili.
- **League**: ogni partita di un membro verificato vale +15 se vinta, −9 se persa, **mai sotto lo 0** (deciso il 2 dicembre 2026, vale anche per `/pike`). Classifica mensile, reset il 1° del mese, vincitori annunciati in #cmimet (dopo l'1:00 del 1°). I punti arrivano subito dalla cronologia FACEIT (`award_from_history`, chi ha vinto si sa appena finisce la partita), non aspettano il referto; contano nel mese in cui la partita **finisce**. Chiave unica partita+squadra (`stack_key`): mai contata due volte. La classifica finale va anche in #historiku-i-ligës e in privato al proprietario del server.
- **Mai committare** `.env`, `bot.db`, `backups/` o qualsiasi token/chiave. Non stampare i segreti nei log o in chat.
- Niente funzioni aggiunte di testa propria: il proprietario decide. Quando una modifica tocca la league, i punti o la verifica, spiega l'effetto prima di farla.

## Struttura

| File | Cosa fa |
|---|---|
| `bot.py` | Client Discord, comandi slash, loop periodici (partite, classifiche, ruoli, ban, fine mese, backup), `/rindertoserverin` |
| `faceit.py` | Client API FACEIT Data v4 (limite 8 richieste/s, retry su 429/5xx) e `parse_stats` |
| `oauth.py` | Login FACEIT + piccolo server web aiohttp (`/faceit/callback`, `/health`) |
| `db.py` | SQLite: link utenti, partite pubblicate, league, classifiche, ban watch, backup |
| `card.py` | Immagini PNG: referto partita, classifica elo, league, scout (font Inter in `fonts/`) |
| `badges.py`, `smurf.py`, `scout.py`, `roles.py` | Badge, controllo smurf severo, `/scout`, ruoli "FACEIT Livello X" |
| `server_layout.py` | **Il layout del server**: ruoli, categorie, canali, permessi, testi iniziali. Il bot lo sincronizza da solo |
| `configura.py` | Chiede e salva nel `.env` i valori del login FACEIT |
| `update.sh` | Aggiornamento automatico da GitHub (cron ogni 2 minuti) |

Comandi Discord (nomi albanesi; nel codice le funzioni e i parametri hanno ancora i nomi italiani, rinominati con `@app_commands.rename`): `/lidh` (collega), `/shkeput [anetari]` (scollega), `/rank [anetari]` (posizione privata in liga ed elo), `/fundit` (ultima partita), `/scout [linku]` (immagine con gli avversari; senza link trova la partita in corso), `/liga`, `/pike anetari pike arsyeja` (punti, solo fondatore), `/sinkronizo` (admin: applica il layout senza cancellare), `/rindertoserverin [emri]` (admin: **cancella tutti i canali** e ricostruisce il server).

## Aggiungere stanze o ruoli, cambiare i testi

Esempi di richieste del proprietario: "cambia il testo di benvenuto", "mi serve una stanza dove scrive solo lo staff", "aggiungi un vocale". Si fanno tutte in `server_layout.py`, poi test e push.

**Nomi delle stanze**: in `server_layout.CH` (chiave interna italiana → nome albanese su Discord, es. `"premi": "cmimet"`). Il codice usa sempre `CH["premi"]`, mai il nome scritto a mano.

Non crearli a mano su Discord: aggiungili in `server_layout.py`.
- Stanza di testo: una riga in `LAYOUT`, es. `("eventet", "members_ro", "Turne dhe mbrëmje loje")`.
- Stanza vocale: `("Lobby", "members", None, "voice")`.
- Testo fisso della stanza (benvenuto, regole…): una voce in `CONTENT` (`{name}`, `{rules}`, `{verify}`, `{league}`, `{prizes}`, `{scout}`, `{comandi}`, `{compagni}` vengono sostituiti). Se il testo cambia, il bot **modifica il suo messaggio** nella stanza invece di scriverne uno nuovo. Nelle stanze dove scrivono i membri (profilo `members`) il messaggio viene anche **fissato** (pin). Non scrivere "1." all'inizio di un grassetto: Discord lo legge come lista e spezza le righe; metti il numero fuori dal grassetto con il punto protetto, nel codice Python `1\\. **Titolo**` (su Discord diventa "1. Titolo"). Icone ed emoji **solo nei titoli** (righe con `#`), mai nel testo sotto: per gli elenchi usa `•`.
- Banner in cima alla stanza: un'immagine in `banners/` e una voce in `BANNERS`. Le immagini si rigenerano con `python3 tools/make_banners.py` (stile APL: rosso #E63946 su rosso scurissimo quasi nero #140A0B, font Big Shoulders; nelle immagini il verde resta solo come colore "buono": vittoria, K/D alto, PICK). Se il file cambia, il bot sostituisce l'immagine; se il banner è nuovo, ripubblica sotto di esso i messaggi del bot (testo, classifica) così resta in cima.
- Ruolo: una voce in `ROLES`.
- Profili di permesso: `public_ro`, `verify`, `members_ro` (scrive solo staff), `bot_ro` (scrive solo il bot), `members`, `staff`. Se ne serve uno nuovo, aggiungilo in `_overwrites()` in `bot.py`.

Dopo il push, al riavvio il bot crea ciò che manca, sistema permessi/descrizioni e scrive in #staff-chat cosa ha fatto. **La sincronizzazione non cancella mai niente**: per togliere una stanza, toglila dal layout e cancellala a mano su Discord.

## Come lavorare

1. Prima di ogni modifica: `git pull`.
2. Dopo la modifica: `bash tests/run_all.sh`. I test usano dati finti, senza rete né token veri. Ogni file deve risultare `OK`. Se aggiungi una funzione, aggiungi anche uno scenario in `tests/`.
3. Prova sul bot vero: `sudo systemctl restart faceit-bot` e guarda il log con `journalctl -u faceit-bot -n 50 --no-pager`.
4. Solo se funziona: commit con un messaggio chiaro e `git push`. Il cron `update.sh` applica le modifiche entro 2 minuti; se lavori direttamente sul Pi, riavvia tu il servizio.
5. Se qualcosa si rompe in produzione: `git log --oneline -5`, poi `git revert <commit>` e push. Non usare `git reset --hard` su commit già pubblicati.

## Configurazione (`.env`, mai nel repo)

`DISCORD_TOKEN`, `FACEIT_API_KEY`, `POLL_SECONDS` (120), `FACEIT_CLIENT_ID`, `FACEIT_CLIENT_SECRET`, `PUBLIC_URL` (`https://pi.tailc904d0.ts.net`, Tailscale Funnel sulla porta 8080), `WEB_PORT` (8080), `MEMBERS_INTENT` (1 solo se "Server Members Intent" è attivo nel Developer Portal, altrimenti il bot non si collega).

Redirect URI registrata su FACEIT App Studio: `https://pi.tailc904d0.ts.net/faceit/callback`. Scope abilitato: solo `openid`.

## Cose da sapere

- Il Data API pubblico di FACEIT **non restituisce il FACEIT Rating** né le foto profilo in modo affidabile: sono stati provati e tolti di proposito.
- Partita in corso: il Data API di solito non la mostra. `/scout` senza link usa `Faceit.ongoing_match`, che prova la cronologia e poi l'endpoint non ufficiale del sito FACEIT (`groupByState`, senza chiave). Se FACEIT lo cambia, `/scout` senza link risponde "nessuna partita in corso": il link funziona sempre. Nel log restano le righe `LIVE-TEST`.
- Logo FACEIT in `assets/` (`faceit_icon.png`, `faceit_wordmark.png` bianco per sfondi scuri): emoji `:faceit:` caricata dalla sincronizzazione e usata sui pulsanti (verifica, login, match room), logo sulla pagina dopo il login, iconcina accanto a "FACEIT · CS2" in fondo alle immagini. Mai il logo grande sulle immagini APL.
- Il database è `bot.db`; i backup giornalieri sono in `backups/` (ultimi 14 giorni).

## Lavorare da VS Code

Il codice gira sul Pi: apri la cartella **direttamente sul Pi** con l'estensione **Remote - SSH** (`ssh <utente>@<pi>` via Tailscale), cartella `~/faceit-bot`. Così modifichi, provi e riavvii il bot vero senza copiare file.

- Task già pronti (Terminale → Esegui attività): **Test: tutti**, **Bot: riavvia servizio**, **Bot: log in diretta**, **Configura login FACEIT**.
- Debug: configurazione "Bot (debug…)". Prima ferma il servizio (`sudo systemctl stop faceit-bot`), altrimenti girano due bot con lo stesso token.
- Interprete Python: `.venv/bin/python` (impostato in `.vscode/settings.json`).

## Stato al 6 dicembre 2026 (APL)

Tradotto in albanese e ribrandizzato APL il 6 dicembre 2026 (stesse funzioni di IPL, sotto). Il server albanese si crea con `/rindertoserverin`. Funzioni:
- verifica all'ingresso con login FACEIT (nickname del server = nick FACEIT, ruolo Membro, ruolo livello);
- referto di ogni partita in #ndeshjet (immagine con le due squadre, badge, MVP, avviso smurf);
- league mensile +15/−9 con classifica che si aggiorna da sola, annuncio dei vincitori il 1° del mese;
- classifica elo, `/scout`, controllo ban degli avversari, `/pike` per il fondatore;
- sincronizzazione del layout del server, backup giornaliero, limiti API FACEIT;
- stanze #kerkoj-shoke e #komandat, vocali (Lobby, Ndeshja 1–3), guide fissate in #scout, #komandat e #kerkoj-shoke.

## Prossimi passi (decide il proprietario)

1. Lanciare `/sinkronizo` una volta nel server (i server creati prima della sincronizzazione non sono ancora "gestiti").
2. Attivare "Server Members Intent" nel Developer Portal, poi `MEMBERS_INTENT=1` nel `.env` e riavvio.
3. Premi decisi il 2 dicembre 2026: solo 3 skin (1° AWP | Asiimov, 2° AK-47 | Nightwish, 3° AK-47 | Frontside Misty), niente prezzi sull'immagine. Sono in `PRIZE_LIST` di `server_layout.py`, foto in `prizes/<posto>.png` (immagini ufficiali con sfondo trasparente, prese da `website/img/skins/<arma>-<paint_index>.png` del repo GitHub Nereziel/cs2-WeaponPaints; il paint_index si trova nel `skins.json` di ByMykel/CSGO-API). In #cmimet c'è **solo un'immagine** (niente testo, niente banner): podio con chi è sul podio adesso, conto alla rovescia e le regole (`PRIZE_RULES`). La fa `render_prizes`, la aggiorna `update_prize_board` solo se cambia qualcosa.
3b. Deciso il 2 dicembre 2026: `/pike` e `/shkeput` di altri utenti restano **solo al Fondatore (Themelues)** (lo Staff non ha `manage_guild` di proposito).
4. **#ndeshjet con tanti giocatori**: proposta di pubblicare solo i momenti speciali (partite con 2+ membri insieme, ACE, 4K, clutch 1v2, 30+ kill, smurf) più un riepilogo serale alle 23. Non ancora deciso.
5. Avviso sul telefono se il bot va offline (es. healthchecks.io o Uptime Kuma sul server Hetzner). Non ancora deciso.
5b. **Nickname sempre uguale a FACEIT**: oggi il nick viene impostato solo una volta, alla verifica (`on_faceit_verified`). Idea: (a) togliere "Cambia nickname" ai membri nel layout; (b) nel loop `level_sync` (ogni 10 min) rimettere il nick FACEIT a chi non ce l'ha (sistema anche membri vecchi e cambi di nick su FACEIT). Il nick del proprietario va cambiato a mano (Discord non lo permette ai bot). Non ancora deciso.
5c. Dopo il passaggio ad APL: rinominare il bot ("APL BOT") e cambiare avatar nel Developer Portal; rinominare l'app su FACEIT App Studio; creare il server albanese con `/rindertoserverin emri:APL – Albanian Pro League`. Avatar, icona e logo generati sono fuori dal repo (mandati al proprietario).
6. Idee scartate di proposito, da non reintrodurre senza richiesta: referral, foto profilo FACEIT sulla card, rating (FACEIT o HLTV), commento ironico sulla card, collegamento tramite nickname, 10man. (I vocali sono stati aggiunti su richiesta del proprietario il 2 dicembre 2026.)
