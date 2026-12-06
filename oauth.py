"""Login with FACEIT (OAuth2 Authorization Code + PKCE) and a tiny web server for the callback.

Env: FACEIT_CLIENT_ID, FACEIT_CLIENT_SECRET, PUBLIC_URL (https://... reachable from the internet),
     WEB_PORT (default 8080). Redirect URL to register in App Studio: PUBLIC_URL + /faceit/callback
"""
import base64
import hashlib
import html
import logging
import os
import secrets
import time
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

log = logging.getLogger("oauth")

def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


DISCOVERY = "https://api.faceit.com/auth/v1/openid_configuration"
AUTHORIZE_URL = "https://accounts.faceit.com/accounts"
STATE_TTL = 15 * 60

# state -> {"guild_id", "user_id", "verifier", "expires"}
_pending: dict[str, dict] = {}
_config: dict | None = None


def enabled() -> bool:
    # The secret is optional: FACEIT "Authorization Code with PKCE" clients may have none.
    return bool(_env("FACEIT_CLIENT_ID") and _env("PUBLIC_URL"))


def redirect_uri() -> str:
    return f"{_env('PUBLIC_URL').rstrip('/')}/faceit/callback"


async def _discovery() -> dict:
    global _config
    if _config is None:
        async with aiohttp.ClientSession() as s:
            async with s.get(DISCOVERY) as r:
                r.raise_for_status()
                _config = await r.json(content_type=None)
        log.info("FACEIT OAuth endpoints: auth=%s token=%s userinfo=%s",
                 _config.get("authorization_endpoint"), _config.get("token_endpoint"),
                 _config.get("userinfo_endpoint"))
    return _config


async def login_url(guild_id: int, user_id: int) -> str:
    """Personal, single-use login link for one Discord member."""
    cfg = await _discovery()
    now = time.time()
    for k in [k for k, v in _pending.items() if v["expires"] < now]:
        _pending.pop(k, None)
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    _pending[state] = {"guild_id": guild_id, "user_id": user_id, "verifier": verifier, "expires": now + STATE_TTL}
    # Only "openid" (Nickname): the scope enabled on the App Studio client
    scope = os.environ.get("FACEIT_SCOPE", "openid").strip() or "openid"
    params = {
        "redirect_popup": "true",
        "response_type": "code", "client_id": _env("FACEIT_CLIENT_ID"), "redirect_uri": redirect_uri(),
        "scope": scope, "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    }
    # Same login page as NextAuth's working FACEIT provider: accounts.faceit.com/accounts
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


async def _exchange(code: str, verifier: str) -> dict:
    """Code -> tokens -> userinfo. Returns {'player_id', 'nickname'}."""
    cfg = await _discovery()
    secret = _env("FACEIT_CLIENT_SECRET")
    auth = aiohttp.BasicAuth(_env("FACEIT_CLIENT_ID"), secret) if secret else None
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(),
            "code_verifier": verifier, "client_id": _env("FACEIT_CLIENT_ID")}
    async with aiohttp.ClientSession() as s:
        async with s.post(cfg["token_endpoint"], data=data, auth=auth) as r:
            body = await r.json(content_type=None)
            if r.status != 200:
                raise RuntimeError(f"token {r.status}: {body}")
        access = body["access_token"]
        async with s.get(cfg["userinfo_endpoint"], headers={"Authorization": f"Bearer {access}"}) as r:
            info = await r.json(content_type=None)
            if r.status != 200:
                raise RuntimeError(f"userinfo {r.status}: {info}")
    log.info("FACEIT userinfo fields: %s", sorted(info.keys()))
    player_id = info.get("guid") or info.get("sub") or info.get("id")
    nickname = info.get("nickname") or info.get("preferred_username") or info.get("name")
    if not player_id:
        raise RuntimeError(f"no player id in userinfo: {sorted(info.keys())}")
    return {"player_id": player_id, "nickname": nickname}


def _logo_uri() -> str:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "faceit_wordmark.png")
    try:
        with open(path, "rb") as fh:
            return "data:image/png;base64," + base64.b64encode(fh.read()).decode()
    except OSError:
        return ""


LOGO = _logo_uri()

PAGE = """<!doctype html><html lang="sq"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#121419;color:#eceef3;
font-family:system-ui,-apple-system,Segoe UI,sans-serif}}.c{{max-width:420px;padding:32px;text-align:center}}
h1{{font-size:28px;margin:0 0 12px}}p{{color:#8c92a0;line-height:1.5}}.a{{height:6px;background:{color};
border-radius:3px;margin-bottom:28px}}.l{{width:180px;margin:0 auto 28px;display:block}}</style></head>
<body><div class="c">{logo}<div class="a"></div>
<h1>{title}</h1><p>{text}</p></div></body></html>"""


def _page(title: str, text: str, ok: bool) -> web.Response:
    return web.Response(
        text=PAGE.format(title=html.escape(title), text=html.escape(text), color="#2ecc71" if ok else "#e74c3c",
                         logo=f'<img class="l" src="{LOGO}" alt="FACEIT">' if LOGO else ""),
        content_type="text/html",
    )


def make_app(on_verified) -> web.Application:
    """on_verified(guild_id, user_id, player_id, nickname) -> (ok: bool, message: str)"""

    async def callback(request: web.Request):
        state = request.query.get("state", "")
        pending = _pending.pop(state, None)
        if not pending or pending["expires"] < time.time():
            return _page("Linku ka skaduar", "Kthehu në Discord dhe kliko përsëri butonin.", False)
        if "error" in request.query or "code" not in request.query:
            return _page("Hyrja u anulua", "Kthehu në Discord dhe provo përsëri kur të duash.", False)
        try:
            user = await _exchange(request.query["code"], pending["verifier"])
            ok, msg = await on_verified(pending["guild_id"], pending["user_id"], user["player_id"], user["nickname"])
        except Exception:
            log.exception("FACEIT login failed")
            return _page("Diçka shkoi keq", "Provo përsëri pas pak. Nëse vazhdon, njofto stafin.", False)
        return _page("U verifikove! ✅" if ok else "Nuk u arrit", msg, ok)

    async def health(_request):
        return web.Response(text="ok")

    app = web.Application()
    app.router.add_get("/faceit/callback", callback)
    app.router.add_get("/health", health)
    return app


async def start(on_verified):
    runner = web.AppRunner(make_app(on_verified))
    await runner.setup()
    port = int(_env("WEB_PORT", "8080"))
    await web.TCPSite(runner, "0.0.0.0", port).start()
    log.info("OAuth web server on :%s, redirect URL %s", port, redirect_uri())
