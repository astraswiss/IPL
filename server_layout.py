"""Layout and texts for /setupserver: a ready Italian CS2 community server."""

# (category, [(channel, kind, read_only, topic)]) - kind: "text" or "voice"
LAYOUT = [
    ("📢 INFO", [
        ("benvenuto", "text", True, "Benvenuto nella community italiana di CS2"),
        ("regole", "text", True, "Le regole del server"),
        ("annunci", "text", True, "Annunci, eventi e tornei"),
        ("collega-faceit", "text", True, "Clicca il pulsante per collegare il tuo account FACEIT"),
    ]),
    ("🏆 FACEIT", [
        ("partite", "text", True, "Il bot pubblica qui il referto di ogni partita"),
        ("classifiche", "text", True, "Classifica elo e league del mese, aggiornate da sole"),
        ("scout", "text", False, "Usa /scout con il link della match room prima del veto"),
    ]),
    ("💬 COMMUNITY", [
        ("generale", "text", False, "Chiacchiere su CS e non solo"),
        ("cerco-team", "text", False, "Cerchi qualcuno con cui giocare? Scrivi qui livello e orario"),
        ("clip", "text", False, "Le vostre clip migliori: clutch, ace e momenti assurdi"),
        ("utility", "text", False, "Smoke, flash e molotov: lineup e consigli"),
        ("off-topic", "text", False, "Tutto il resto"),
    ]),
    ("🔊 VOCALI", [
        ("Lobby", "voice", False, None),
        ("Squadra 1", "voice", False, 5),
        ("Squadra 2", "voice", False, 5),
        ("10man · Team A", "voice", False, 5),
        ("10man · Team B", "voice", False, 5),
    ]),
]

WELCOME = """# Benvenuto nella community italiana di CS2 🇮🇹

Qui si gioca su **FACEIT**, si fanno squadre e ci si sfida ogni mese.

**Come iniziare**
1. Vai in <#{link}> e clicca **Link FACEIT** per collegare il tuo account
2. Dopo ogni tua partita il bot pubblica il referto in <#{matches}>
3. Ogni mese c'è la **league**: **+15** a vittoria, **−9** a sconfitta. Classifiche in <#{boards}>
4. Cerchi compagni? Scrivi in <#{lfg}>

Leggi le <#{rules}> e buon game! 🎯"""

RULES = """# Regole 📜

1. **Rispetto** per tutti. Il trash talk va bene, gli insulti personali no.
2. **Niente cheat**, smurf con account altrui o boosting. Ban immediato.
3. **Un solo account FACEIT** a testa, il tuo.
4. Niente spam, pubblicità o link sospetti.
5. Clip e lineup nei canali giusti, così si trovano.
6. Lo staff ha l'ultima parola.

Giocando qui accetti queste regole. 🤝"""
