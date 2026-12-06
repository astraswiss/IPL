"""Layout, roles, permissions and texts for the server (all user-facing text in Albanian)."""

# Channel names. The keys are the internal names used in the code (they were Italian at first);
# the values are what Discord shows. To rename a room on Discord, change the value only.
CH = {
    "benvenuto": "mirese-vini",
    "regole": "rregullat",
    "verifica": "verifikimi",
    "annunci": "njoftime",
    "league": "liga",
    "premi": "cmimet",
    "storico-league": "historiku-i-ligës",
    "partite": "ndeshjet",
    "classifica-elo": "renditja-elo",
    "generale": "biseda",
    "cerco-compagni": "kerkoj-shoke",
    "comandi": "komandat",
    "scout": "scout",
    "staff-chat": "staff-chat",
}

# Roles, top to bottom. perms: names of discord.Permissions flags.
ROLES = [
    {"key": "founder", "name": "👑 Themelues", "color": 0xF1C40F, "hoist": True, "perms": ["administrator"]},
    {"key": "staff", "name": "🛡️ Staf", "color": 0x3498DB, "hoist": True,
     "perms": ["manage_messages", "kick_members", "moderate_members", "manage_nicknames", "view_audit_log"]},
    {"key": "member", "name": "✅ Anëtar", "color": 0x95A5A6, "hoist": False, "perms": []},
]

# Roles made by older versions of the setup: removed when the server is rebuilt
OLD_ROLES = ["🔔 Eventi", "🔔 10man", "🔔 Cerco team", "👑 Fondatore", "🛡️ Staff", "✅ Membro"]

# HOW TO ADD A ROOM: add one line to LAYOUT, e.g. ("eventet", "members_ro", "Turne dhe mbrëmje loje"),
# optionally a first message in CONTENT, then push. The bot creates it within ~2 minutes
# (it syncs the layout at every start, and on /sinkronizo). Nothing is ever deleted by the sync.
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
    ("📌 FILLO KËTU", [
        (CH["benvenuto"], "public_ro", "Mirë se vini në komunitet"),
        (CH["regole"], "public_ro", "Rregullat e serverit"),
        (CH["verifica"], "verify", "Verifikohu me llogarinë tënde FACEIT për të hyrë"),
    ]),
    ("📢 INFO", [
        (CH["annunci"], "members_ro", "Njoftimet zyrtare"),
    ]),
    ("🏆 LIGA", [
        (CH["league"], "bot_ro", "Renditja e muajit: +15 për fitore, -9 për humbje. Përditësohet vetë"),
        (CH["premi"], "members_ro", "Çmimet e muajit dhe fituesit"),
        (CH["storico-league"], "bot_ro", "Renditja përfundimtare e çdo muaji"),
        (CH["partite"], "bot_ro", "Raporti i çdo ndeshjeje të anëtarëve"),
        (CH["classifica-elo"], "bot_ro", "Renditja elo e serverit, përditësohet automatikisht"),
    ]),
    ("💬 KOMUNITETI", [
        (CH["generale"], "members", "Muhabet për CS dhe jo vetëm"),
        (CH["cerco-compagni"], "members", "Kërkon dikë për të luajtur? Shkruaj nivelin, rolin dhe orarin"),
        (CH["comandi"], "members", "Përdor këtu komandat e botit: /rank, /fundit, /liga, /scout"),
        (CH["scout"], "members", "Përdor /scout para veto-s: gjen vetë ndeshjen tënde që po luhet"),
    ]),
    ("🔊 ZËRI", [
        ("Lobby", "members", None, "voice"),
        ("Ndeshja 1", "members", None, "voice"),
        ("Ndeshja 2", "members", None, "voice"),
        ("Ndeshja 3", "members", None, "voice"),
    ]),
    ("🛡️ STAF", [
        (CH["staff-chat"], "staff", "Vetëm stafi"),
    ]),
]

WELCOME = """# Mirë se vini në {name} 🇦🇱

Komuniteti shqiptar i **Counter-Strike 2** në **FACEIT**.

**Çdo muaj ka ligë:** çdo ndeshje jote në FACEIT vlen pikë, **+15** kur fiton dhe **−9** kur humb, pa rënë kurrë nën 0. Kush e mbyll muajin në krye fiton **çmimet**.

**Për të hyrë**
1. Lexo <#{rules}>
2. Shko te <#{verify}>, kliko **Verifikohu me FACEIT** dhe hyr me llogarinë tënde

**Pas verifikimit**
• Gjej me kë të luash te <#{compagni}> dhe takohuni në kanalet e zërit
• Përdor komandat e botit te <#{comandi}>
• Ndeshjet e tua numërohen vetë: renditja te <#{league}>, çmimet te <#{prizes}>

Lojë të mbarë!"""

RULES = """# Rregullat e {name} 📜

1\\. **Respekt** — pak trash talk në lojë shkon; fyerjet personale, racizmi dhe diskriminimi jo.
2\\. **Pa cheat, boosting apo llogari të të tjerëve** — ban i menjëhershëm dhe përfundimtar.
3\\. **Vetëm një llogari FACEIT për person** — e jotja, e verifikuar me hyrjen zyrtare.
4\\. **Pa spam, reklama apo linke të dyshimta**
5\\. **Pa përmbajtje NSFW**
6\\. **Fjalën e fundit e ka stafi** — për çdo problem shkruaji një anëtari të Stafit.

Duke u verifikuar pranon këto rregulla."""

VERIFY = """## Verifikohu për të hyrë 🔐
Kliko butonin dhe hyr me **llogarinë tënde FACEIT**. Për pak sekonda:

• hyn në komunitet dhe sheh të gjitha kanalet
• llogaria jote FACEIT lidhet: ndeshjet e tua numërohen për ligën
• emri yt në server bëhet nickname-i yt në FACEIT
• merr rolin me nivelin tënd FACEIT

Duke u verifikuar konfirmon që ke lexuar dhe pranuar <#{rules}>."""

# Prizes of the month, shown as a podium image in the prizes room (pictures in prizes/<place>.png).
# To change a prize: edit the line and replace the picture (official item image, transparent PNG).
PRIZE_LIST = [
    {"place": 1, "weapon": "AWP", "skin": "Asiimov", "wear": "Field-Tested"},
    {"place": 2, "weapon": "AK-47", "skin": "Nightwish", "wear": "Field-Tested"},
    {"place": 3, "weapon": "AK-47", "skin": "Frontside Misty", "wear": "Field-Tested"},
]

# Rules printed inside the #premi image (the room has no text and no banner: everything is in the image)
PRIZE_RULES = [
    "Çdo ndeshje FACEIT CS2 pas verifikimit: +15 kur fiton, −9 kur humb, kurrë nën 0",
    "Renditja rifillon nga zero më 1 të çdo muaji",
    "Fituesit shpallen këtu dhe stafi i kontakton për çmimet",
    "Pjesëmarrja është falas. Llogaritë e ndara, smurf ose boosting çojnë në përjashtim",
]


SCOUT = """## 🔎 Si ta përdorësh scout-in
Para veto-s, zbulo për pak sekonda kundër kujt luan:

1\\. Hyr në match room-in tënd në FACEIT
2\\. Këtu shkruaj `/scout` dhe dërgo: boti e gjen vetë ndeshjen tënde që po luhet
3\\. Boti të dërgon një imazh me çdo kundërshtar: elo, nivelin, formën dhe statistikat e 20 ndeshjeve të fundit (fitore, K/D, ADR, HS%), kush luan në party, smurf të mundshëm dhe hartat **për ban** (më të mirat e tyre) dhe **për pick** (më të dobëtat e tyre)

Për të parë ndeshjen e dikujt tjetër, ngjit linkun e match room-it te fusha **linku**. Nëse në ndeshje nuk ka asnjë anëtar të verifikuar, sheh scout-in e të dy skuadrave."""

COMMANDS = """## 🤖 Komandat e botit
Shkruaj `/` këtu poshtë dhe zgjidh komandën:

• `/rank` — pozicioni yt në ligë dhe në elo, me pikët e tua. Zgjidh një **anetari** për të parë pozicionin e dikujt tjetër (përgjigjen e sheh vetëm ti)
• `/fundit` — raporti i ndeshjes tënde të fundit në FACEIT
• `/liga` — renditja e ligës së muajit
• `/scout` — analizon kundërshtarët e ndeshjes tënde që po luhet, para veto-s (më mirë te <#{scout}>)
• `/lidh` — lidh llogarinë tënde FACEIT, nëse nuk e ke bërë ende te <#{verify}>
• `/shkeput` — shkëput llogarinë tënde: ndeshjet e tua nuk numërohen më për ligën

Renditjet përditësohen vetë te <#{league}>, s'ka nevojë t'i kërkosh këtu."""

LFG = """## 🎮 Kërkon dikë për të luajtur?
Shkruaj një mesazh kështu:
> **Niveli:** 7 · **Roli:** entry / AWP / support · **Kur:** sonte nga ora 21

Pastaj takohuni në një kanal zëri **Ndeshja** dhe luani bashkë!"""

# First message posted when a channel is CREATED, then edited whenever the text changes.
# {name}, {rules}, {verify}, {league}, {prizes}, {scout}, {comandi}, {compagni} are replaced with the
# community name and channel links. In rooms where members write, the bot also pins it.
CONTENT = {
    CH["benvenuto"]: WELCOME,
    CH["regole"]: RULES,
    CH["verifica"]: VERIFY,   # also gets the "Verifikohu me FACEIT" button
    CH["cerco-compagni"]: LFG,
    CH["comandi"]: COMMANDS,
    CH["scout"]: SCOUT,
}

# Banner image at the top of a channel (files in banners/, made by tools/make_banners.py).
# The bot posts it as the FIRST message; if the file changes, it replaces the image.
# Removing a channel from here makes the bot delete its banner message there.
# The league and elo rooms have none on purpose: their board image already has the banner look.
BANNERS = {
    CH["benvenuto"]: "banners/benvenuto.gif",
    CH["regole"]: "banners/regole.png",
    CH["verifica"]: "banners/verifica.png",
    CH["annunci"]: "banners/annunci.png",
    CH["partite"]: "banners/partite.png",
}
