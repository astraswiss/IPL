"""Layout, roles, permissions and texts for /setupserver (Italian CS2 community MVP)."""

# Roles, top to bottom. perms: names of discord.Permissions flags.
ROLES = [
    {"key": "founder", "name": "👑 Fondatore", "color": 0xF1C40F, "hoist": True, "perms": ["administrator"]},
    {"key": "staff", "name": "🛡️ Staff", "color": 0x3498DB, "hoist": True,
     "perms": ["manage_messages", "kick_members", "moderate_members", "mute_members",
               "move_members", "manage_nicknames", "view_audit_log"]},
    {"key": "member", "name": "✅ Membro", "color": 0x95A5A6, "hoist": False, "perms": []},
    {"key": "ping_events", "name": "🔔 Eventi", "color": 0, "hoist": False, "perms": [], "mentionable": True},
    {"key": "ping_lfg", "name": "🔔 Cerco team", "color": 0, "hoist": False, "perms": [], "mentionable": True},
]

# Who can see / write in each channel:
#   public_ro    everyone (also not verified) can read, only staff writes   -> welcome, rules
#   verify       everyone reads, nobody writes (button only)                 -> verification
#   members_ro   members read, only founder + staff write                    -> announcements
#   bot_ro       members read, only the bot (and founder) writes             -> reports, boards, buttons
#   members      members read and write                                      -> chat
#   staff        only staff + founder                                        -> staff room, logs
LAYOUT = [
    ("📌 INIZIA QUI", [
        ("benvenuto", "text", "public_ro", "Benvenuto nella community"),
        ("regole", "text", "public_ro", "Le regole del server"),
        ("verifica", "text", "verify", "Accetta le regole per entrare"),
    ]),
    ("📢 INFO", [
        ("annunci", "text", "members_ro", "Annunci ufficiali"),
        ("ruoli", "text", "bot_ro", "Scegli le notifiche che vuoi ricevere"),
        ("collega-faceit", "text", "bot_ro", "Collega il tuo account FACEIT"),
    ]),
    ("🏆 LEAGUE", [
        ("league", "text", "bot_ro", "Classifica del mese: +15 a vittoria, -9 a sconfitta. Si aggiorna da sola"),
        ("premi", "text", "members_ro", "I premi del mese e i vincitori"),
        ("partite", "text", "bot_ro", "Il referto di ogni partita dei membri"),
        ("classifica-elo", "text", "bot_ro", "Classifica elo del server, aggiornata in automatico"),
    ]),
    ("💬 COMMUNITY", [
        ("generale", "text", "members", "Chiacchiere su CS e non solo"),
        ("cerco-team", "text", "members", "Cerchi compagni? Scrivi livello, ruolo e orario"),
        ("clip", "text", "members", "Clutch, ace e momenti assurdi"),
        ("utility", "text", "members", "Smoke, flash e molotov: lineup e consigli"),
        ("scout", "text", "members", "Usa /scout con il link della match room prima del veto"),
        ("off-topic", "text", "members", "Tutto il resto"),
    ]),
    ("🔊 VOCALI", [
        ("Lobby", "voice", "members", 0),
        ("Squadra 1", "voice", "members", 5),
        ("Squadra 2", "voice", "members", 5),
    ]),
    ("🛡️ STAFF", [
        ("staff-chat", "text", "staff", "Solo staff"),
        ("log", "text", "staff", "Log del bot"),
        ("Staff", "voice", "staff", 0),
    ]),
]

WELCOME = """# Benvenuto in {name} 🇮🇹

La community italiana di **Counter-Strike 2** su **FACEIT**.

🏆 **Ogni mese c'è la league:** ogni tua partita FACEIT vale punti, **+15** se vinci e **−9** se perdi. Chi chiude il mese in cima vince i **premi**.

**Per entrare**
1. Leggi le <#{rules}>
2. Vai in <#{verify}>, clicca **Entra nella community** e accedi con FACEIT

Da lì in poi le tue partite contano da sole: classifica in <#{league}>, premi in <#{prizes}>. Buon game! 🎯"""

RULES = """# Regole di {name} 📜

**1. Rispetto.** Il trash talk in partita ci sta, insulti personali, razzismo e discriminazioni no.
**2. Niente cheat, boosting o account altrui.** Ban immediato e definitivo.
**3. Un solo account FACEIT a testa**, il tuo.
**4. Niente spam, pubblicità o link sospetti.**
**5. Usa i canali giusti**: clip in #clip, lineup in #utility, ricerca compagni in #cerco-team.
**6. Niente contenuti NSFW.**
**7. Lo staff ha l'ultima parola.** Problemi? Scrivi a un membro dello 🛡️ Staff.

Entrando nella community accetti queste regole. 🤝"""

VERIFY = """## Pronto a entrare?
Clicca il pulsante e accedi con il tuo **account FACEIT**: così verifichiamo che sei tu, colleghiamo il tuo profilo e il tuo nome nel server diventa il tuo nick FACEIT.

Entrando confermi di aver letto e accettato le <#{rules}>."""

ROLES_TEXT = """## 🔔 Notifiche
Scegli per cosa vuoi essere taggato. Clicca di nuovo per toglierla.

🔔 **Eventi**: novità sulla league, premi e annunci
🔔 **Cerco team**: quando qualcuno cerca compagni"""

LINK_TEXT = """## 🎮 Collega il tuo FACEIT
Clicca il pulsante e scrivi il tuo nickname FACEIT.

Da quel momento:
• ogni tua partita compare in <#{matches}>
• prendi punti nella **league del mese** (+15 vittoria, −9 sconfitta) e giochi per i premi
• ricevi il ruolo con il tuo **livello FACEIT**"""

PRIZES = """# 🎁 Premi della league

A fine mese i primi della classifica in <#{league}> vincono:

🥇 **1° posto**: _da definire_
🥈 **2° posto**: _da definire_
🥉 **3° posto**: _da definire_

**Come funziona**
• Conta ogni partita FACEIT CS2 giocata dopo esserti verificato: **+15** vittoria, **−9** sconfitta
• La classifica si azzera il 1° di ogni mese
• I vincitori vengono annunciati qui e taggati
• Partecipare è gratis. Account condivisi, smurf o boosting = esclusione

Lo staff contatta i vincitori per la consegna del premio."""
