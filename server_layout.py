"""Layout, roles, permissions and texts for /setupserver (all in Italian)."""

# Roles, top to bottom. perms: names of discord.Permissions flags.
ROLES = [
    {"key": "founder", "name": "👑 Fondatore", "color": 0xF1C40F, "hoist": True, "perms": ["administrator"]},
    {"key": "staff", "name": "🛡️ Staff", "color": 0x3498DB, "hoist": True,
     "perms": ["manage_messages", "kick_members", "moderate_members", "manage_nicknames", "view_audit_log"]},
    {"key": "member", "name": "✅ Membro", "color": 0x95A5A6, "hoist": False, "perms": []},
]

# Roles made by older versions of the setup: removed when the server is rebuilt
OLD_ROLES = ["🔔 Eventi", "🔔 10man", "🔔 Cerco team"]

# HOW TO ADD A ROOM: add one line to LAYOUT, e.g. ("eventi", "members_ro", "Tornei e serate"),
# optionally a first message in CONTENT, then push. The bot creates it within ~2 minutes
# (it syncs the layout at every start, and on /sincronizza). Nothing is ever deleted by the sync.
# Voice room: ("Lobby", "members", None, "voice").
#
# Who can see / write in each channel:
#   public_ro    everyone (also not verified) reads, only founder + staff write
#   verify       everyone reads, nobody writes (button only), hidden once verified
#   members_ro   verified members read, only founder + staff write
#   bot_ro       verified members read, only the bot (and the founder, as admin) writes
#   members      verified members read and write
#   staff        only founder + staff
LAYOUT = [
    ("📌 INIZIA QUI", [
        ("benvenuto", "public_ro", "Benvenuto nella community"),
        ("regole", "public_ro", "Le regole del server"),
        ("verifica", "verify", "Verificati con il tuo account FACEIT per entrare"),
    ]),
    ("📢 INFO", [
        ("annunci", "members_ro", "Annunci ufficiali"),
    ]),
    ("🏆 LEAGUE", [
        ("league", "bot_ro", "Classifica del mese: +15 a vittoria, -9 a sconfitta. Si aggiorna da sola"),
        ("premi", "members_ro", "I premi del mese e i vincitori"),
        ("storico-league", "bot_ro", "La classifica finale di ogni mese"),
        ("partite", "bot_ro", "Il referto di ogni partita dei membri"),
        ("classifica-elo", "bot_ro", "Classifica elo del server, aggiornata in automatico"),
    ]),
    ("💬 COMMUNITY", [
        ("generale", "members", "Chiacchiere su CS e non solo"),
        ("cerco-compagni", "members", "Cerchi qualcuno con cui giocare? Scrivi livello, ruolo e orario"),
        ("comandi", "members", "Usa qui i comandi del bot: /rank, /ultima, /league, /scout"),
        ("scout", "members", "Usa /scout prima del veto: trova da solo la tua partita in corso"),
    ]),
    ("🔊 VOCALI", [
        ("Lobby", "members", None, "voice"),
        ("Partita 1", "members", None, "voice"),
        ("Partita 2", "members", None, "voice"),
        ("Partita 3", "members", None, "voice"),
    ]),
    ("🛡️ STAFF", [
        ("staff-chat", "staff", "Solo staff"),
    ]),
]

WELCOME = """# Benvenuto in {name} 🇮🇹

La community italiana di **Counter-Strike 2** su **FACEIT**.

**Ogni mese c'è la league:** ogni tua partita FACEIT vale punti, **+15** se vinci e **−9** se perdi, senza mai scendere sotto lo 0. Chi chiude il mese in cima vince i **premi**.

**Per entrare**
1. Leggi le <#{rules}>
2. Vai in <#{verify}>, clicca **Verificati con FACEIT** e accedi con il tuo account

**Dopo la verifica**
• Cerca con chi giocare in <#{compagni}> e ritrovatevi nei vocali
• Usa i comandi del bot in <#{comandi}>
• Le tue partite contano da sole: classifica in <#{league}>, premi in <#{prizes}>

Buon game!"""

RULES = """# Regole di {name} 📜

1\\. **Rispetto** — il trash talk in partita ci sta; insulti personali, razzismo e discriminazioni no.
2\\. **Niente cheat, boosting o account altrui** — ban immediato e definitivo.
3\\. **Un solo account FACEIT a testa** — il tuo, verificato con il login.
4\\. **Niente spam, pubblicità o link sospetti**
5\\. **Niente contenuti NSFW**
6\\. **Lo staff ha l'ultima parola** — per qualsiasi problema scrivi a un membro dello Staff.

Verificandoti accetti queste regole."""

VERIFY = """## Verificati per entrare 🔐
Clicca il pulsante e accedi con il tuo **account FACEIT**. In pochi secondi:

• entri nella community e vedi tutti i canali
• il tuo account FACEIT viene collegato: le tue partite contano per la league
• il tuo nome nel server diventa il tuo nickname FACEIT
• ricevi il ruolo con il tuo livello FACEIT

Verificandoti confermi di aver letto e accettato le <#{rules}>."""

# Prizes of the month, shown as a podium image under the #premi text (pictures in prizes/<place>.png).
# To change a prize: edit the line and replace the picture (official item image, transparent PNG).
PRIZE_LIST = [
    {"place": 1, "weapon": "AWP", "skin": "Asiimov", "wear": "Field-Tested"},
    {"place": 2, "weapon": "AK-47", "skin": "Nightwish", "wear": "Field-Tested"},
    {"place": 3, "weapon": "AK-47", "skin": "Frontside Misty", "wear": "Field-Tested"},
]

PRIZES = """# 🎁 Premi della league

A fine mese i primi tre della classifica in <#{league}> vincono le skin qui sotto. L'immagine si aggiorna da sola e mostra chi è sul podio in questo momento.

**Come funziona**
• Conta ogni partita FACEIT CS2 giocata dopo esserti verificato: **+15** se vinci, **−9** se perdi. I punti non scendono mai sotto lo 0
• La classifica si azzera il 1° di ogni mese
• I vincitori vengono annunciati qui e taggati
• Partecipare è gratis. Account condivisi, smurf o boosting portano all'esclusione

Lo staff contatta i vincitori per la consegna dei premi."""


SCOUT = """## 🔎 Come usare lo scout
Prima del veto, scopri in pochi secondi contro chi giochi:

1\\. Entra nella tua match room su FACEIT
2\\. Qui scrivi `/scout` e invia: il bot trova da solo la tua partita in corso
3\\. Il bot ti manda un'immagine con ogni avversario: elo, livello, forma e statistiche delle ultime 20 partite (vittorie, K/D, ADR, HS%), chi gioca in party, possibili smurf e le mappe **da bannare** (le loro migliori) e **da scegliere** (le loro peggiori)

Per guardare la partita di qualcun altro, incolla il link della match room nel campo **stanza**. Se nella partita non c'è nessun membro verificato, vedi lo scout di entrambe le squadre."""

COMMANDS = """## 🤖 Comandi del bot
Scrivi `/` qui sotto e scegli il comando:

• `/rank` — la tua posizione nella league e nell'elo, con i tuoi punti. Scegli un **utente** per vedere quella di un altro membro (la risposta la vedi solo tu)
• `/ultima` — il referto della tua ultima partita FACEIT
• `/league` — la classifica della league del mese
• `/scout` — analizza gli avversari della tua partita in corso prima del veto (meglio in <#{scout}>)
• `/collega` — collega il tuo account FACEIT, se non l'hai già fatto in <#{verify}>
• `/scollega` — scollega il tuo account: le tue partite smettono di contare per la league

Le classifiche si aggiornano da sole in <#{league}>, non serve chiederle qui."""

LFG = """## 🎮 Cerchi qualcuno con cui giocare?
Scrivi un messaggio così:
> **Livello:** 7 · **Ruolo:** entry / AWP / support · **Quando:** stasera dalle 21

Poi ci si trova in un vocale **Partita** e si gioca insieme!"""

# First message posted when a channel is CREATED, then edited whenever the text changes.
# {name}, {rules}, {verify}, {league}, {prizes}, {scout}, {comandi}, {compagni} are replaced with the
# community name and channel links. In rooms where members write, the bot also pins it.
CONTENT = {
    "benvenuto": WELCOME,
    "regole": RULES,
    "verifica": VERIFY,   # also gets the "Verificati con FACEIT" button
    "premi": PRIZES,
    "cerco-compagni": LFG,
    "comandi": COMMANDS,
    "scout": SCOUT,
}

# Banner image at the top of a channel (files in banners/, made by tools/make_banners.py).
# The bot posts it as the FIRST message; if the file changes, it replaces the image.
# Removing a channel from here makes the bot delete its banner message there.
# #league and #classifica-elo have none on purpose: their board image already has the banner look.
BANNERS = {
    "benvenuto": "banners/benvenuto.gif",
    "regole": "banners/regole.png",
    "verifica": "banners/verifica.png",
    "annunci": "banners/annunci.png",
    "premi": "banners/premi.png",
    "partite": "banners/partite.png",
}
