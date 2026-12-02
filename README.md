# FACEIT Bot

After every FACEIT CS2 match played by linked members, the bot posts an image card in the server with the result, everyone's stats and the MVP.

## Install on a Raspberry Pi

```bash
cd ~
gh repo clone astraswiss/faceitbot faceit-bot
cd faceit-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env        # paste DISCORD_TOKEN and FACEIT_API_KEY
.venv/bin/python bot.py   # test: it should print "Online as ..."
```

Keep it running (also after a reboot):

```bash
sed -i "s#User=pi#User=$USER#; s#/home/pi#$HOME#g" faceit-bot.service
sudo cp faceit-bot.service /etc/systemd/system/
sudo systemctl enable --now faceit-bot
journalctl -u faceit-bot -f      # logs
```

Update:

```bash
cd ~/faceit-bot && git pull && sudo systemctl restart faceit-bot
```

## Discord commands

- `/setupserver name:<community name>` (admin, bot needs Administrator): builds the whole community: roles (Fondatore, Staff, Membro, notification roles), a LEAGUE category (#league with the self-updating monthly table, #premi for prizes, #partite, #classifica-elo), verification at the entrance (new people only see welcome, rules and verify until they accept), announcement channels only staff can write in, bot-only channels for reports and boards, notification role buttons, FACEIT link button, leaderboards and level roles. Safe to run again: it creates what is missing and re-applies permissions.
- `/channel` (admin): run it in the channel where reports should go
- `/setup` (admin): posts the message with the "Link FACEIT" button
- `/link nickname` or the button: everyone links their own account (admins: `/link nickname @user`)
- `/unlink`: unlink yourself (admins: `/unlink @user`)
- `/last`: report of your latest match right away (good for testing)
- `/leaderboard` (admin): posts an elo leaderboard image that updates itself every 10 minutes and after every match
- `/scout link-of-match-room`: before the veto, shows every opponent (level, elo, win rate, K/D, form, best/worst map, smurf check) and suggests which maps to ban and pick
- `/leagueboard` (admin): posts the league table that updates itself after every match and every 10 minutes, and switches to the new month by itself
- `/league`: monthly league. Every match of a linked member counts, even solo: +15 for a win, -9 for a loss (admins can require playing together with `/leaguestack`). On the 1st of the month the bot announces last month's top 3.
- `/levelroles on` (admin): every linked member gets a colored **FACEIT Level X** role, updated every 10 minutes. The bot needs the **Manage Roles** permission and its role must be above the level roles.

The bot checks for new matches every 2 minutes (`POLL_SECONDS`). A FACEIT account can only be linked to one member per server.


## Auto-update

Once the bot runs as a service, this checks GitHub every 2 minutes and restarts the bot when there is new code:

```bash
(crontab -l 2>/dev/null; echo "*/2 * * * * $HOME/faceit-bot/update.sh >> $HOME/faceit-bot/update.log 2>&1") | crontab -
```

Log: `cat ~/faceit-bot/update.log`

## Smurfs and bans

- **SMURF?** badge (with the evidence under the card) only when *all* of these hold: at most 100 FACEIT matches, level 8+, 60%+ win rate, average K/D 1.30+, and K/D 1.40+ in this match. It's a suspicion, not proof.
- **Ban watch**: every 6 hours the bot re-checks the opponents of the last 14 days of matches and announces anyone who got a *new* FACEIT ban after playing you.

## Login with FACEIT (verified onboarding)

When these are set in `.env`, the verify button, the Link FACEIT button and `/link` use the real FACEIT login: the member gets the Member role, their FACEIT account is linked (a verified login replaces anyone who had linked that account by nickname) and their server nickname becomes their FACEIT nickname.

```
FACEIT_CLIENT_ID=...
FACEIT_CLIENT_SECRET=...
PUBLIC_URL=https://your-public-address
WEB_PORT=8080
```

1. Make the Pi reachable over HTTPS, e.g. Tailscale Funnel: `sudo tailscale funnel --bg 8080` → it prints `https://<pi-name>.<tailnet>.ts.net`, that's `PUBLIC_URL`.
2. In FACEIT App Studio → your app → OAuth2: create the consent screen and a client, set the Redirect URL to `PUBLIC_URL/faceit/callback`, copy Client ID and Secret into `.env`.
3. Restart the bot. Test: `curl PUBLIC_URL/health` should print `ok`.
