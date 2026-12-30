"""Gerenciador (multi-conta), atualizador e servidor web."""
from __future__ import annotations

import asyncio
import hmac
import logging
import re
import webbrowser
from pathlib import Path

import aiohttp
from aiohttp import web

from . import __version__
from .config import Account, Settings, data_dir
from .gql import Manifest
from .miner import Miner

log = logging.getLogger("tosco")
STATIC = Path(__file__).parent / "static"
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


def _ver(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


class App:
    def __init__(self, root: Path | None = None):
        self.root = root or data_dir()
        self.settings_path = self.root / "settings.json"
        self.settings = Settings.load(self.settings_path)
        self.manifest = Manifest.load(self.root)
        self.session: aiohttp.ClientSession | None = None
        self.miners: dict[str, Miner] = {}
        self.update_info: dict = {"current": __version__, "latest": None, "url": None}
        self._bg: list[asyncio.Task] = []

    # ---- ciclo de vida ----
    async def start(self) -> None:
        self.session = aiohttp.ClientSession()
        for name in Account.list_names(self.root) or ["principal"]:
            self.add_account(name)
        from .health import Watchdog
        self.watchdog = Watchdog(self)
        self._bg = [asyncio.create_task(self._update_loop()), asyncio.create_task(self.watchdog.loop())]

    async def stop(self) -> None:
        for t in self._bg:
            t.cancel()
        await asyncio.gather(*(m.stop() for m in self.miners.values()), return_exceptions=True)
        if self.session:
            await self.session.close()

    def add_account(self, name: str) -> Miner:
        if name in self.miners:
            return self.miners[name]
        acc = Account.load(self.root, name)
        m = Miner(self.root, acc, self.settings, self.manifest, self.session, self.notify,
                  self.refresh_manifest)
        self.miners[name] = m
        m.start()
        return m

    # ---- notificações ----
    async def notify(self, text: str) -> None:
        s = self.settings
        try:
            if s.discord_webhook.startswith("https://"):
                await self.session.post(s.discord_webhook, json={"content": text})
            if s.ntfy_topic:
                await self.session.post(f"https://ntfy.sh/{s.ntfy_topic}", data=text.encode("utf8"))
            if s.telegram_token and s.telegram_chat:
                await self._telegram(s.telegram_token, "sendMessage", chat_id=s.telegram_chat, text=text)
        except aiohttp.ClientError as e:
            log.warning("notificação falhou: %s", type(e).__name__)  # sem a URL (ela contém o token)

    async def _telegram(self, token: str, method: str, **params) -> dict:
        try:
            async with self.session.post(f"https://api.telegram.org/bot{token}/{method}", json=params,
                                         timeout=aiohttp.ClientTimeout(total=15)) as r:
                return await r.json(content_type=None)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "description": type(e).__name__}

    async def h_telegram(self, req):
        """Configura o Telegram: 'detect' acha seu chat (você manda 1 mensagem ao bot), 'test' envia um aviso."""
        d = await req.json()
        tok = str(d.get("token") or self.settings.telegram_token).strip()
        if d.get("action") == "detect":
            me = await self._telegram(tok, "getMe")
            if not me.get("ok"):
                return web.json_response({"error": "Token inválido. Copie de novo do @BotFather."}, status=400)
            ups = await self._telegram(tok, "getUpdates", limit=20)
            chats = [((u.get("message") or {}).get("chat") or {}) for u in ups.get("result", [])]
            chats = [c for c in chats if c.get("id")]
            if not chats:
                return web.json_response({"error": f"Abra o Telegram, procure @{me['result']['username']}, toque em Iniciar e mande 'oi'. Depois clique de novo.",
                                          "bot": me["result"]["username"]}, status=404)
            chat = str(chats[-1]["id"])
            self.settings.apply({"telegram_token": tok, "telegram_chat": chat})
            self.settings.save(self.settings_path)
            await self._telegram(tok, "sendMessage", chat_id=chat, text="✅ Tosco Twitch Drops Mine conectado! Você receberá avisos aqui.")
            return web.json_response({"ok": True, "bot": me["result"]["username"]})
        if d.get("action") == "test":
            if not (self.settings.telegram_token and self.settings.telegram_chat):
                return web.json_response({"error": "Configure primeiro."}, status=400)
            r = await self._telegram(self.settings.telegram_token, "sendMessage", chat_id=self.settings.telegram_chat, text="🔔 Teste de aviso")
            return web.json_response({"ok": bool(r.get("ok")), "error": "" if r.get("ok") else r.get("description", "falhou")})
        if d.get("action") == "off":
            self.settings.apply({"telegram_token": "", "telegram_chat": ""})
            self.settings.save(self.settings_path)
            return web.json_response({"ok": True})
        return web.json_response({"error": "ação inválida"}, status=400)

    # ---- autoatualização (dados, não código) ----
    async def refresh_manifest(self) -> bool:
        if not self.settings.auto_update_manifest:
            return False
        try:
            changed = await self.manifest.refresh(self.session, self.settings.manifest_url)
        except Exception as e:  # noqa: BLE001
            log.warning("falha ao atualizar manifesto: %s", e)
            return False
        if changed:
            log.info("manifesto atualizado para %s", self.manifest.updated)
            for m in self.miners.values():          # mesmo objeto Manifest: já vale
                m._wake.set()
        return changed

    async def check_release(self) -> None:
        repo = self.settings.release_repo
        if not self.settings.check_releases:
            return
        async with self.session.get(f"https://api.github.com/repos/{repo}/releases/latest",
                                    headers={"Accept": "application/vnd.github+json"}) as r:
            if r.status != 200:
                return
            j = await r.json()
        tag = str(j.get("tag_name", ""))
        if tag and _ver(tag) > _ver(__version__):
            self.update_info.update(latest=tag.lstrip("v"), url=j.get("html_url"))

    async def _update_loop(self) -> None:
        while True:
            try:
                await self.refresh_manifest()
                await self.check_release()
            except Exception as e:  # noqa: BLE001
                log.warning("update loop: %s", e)
            await asyncio.sleep(6 * 3600)

    # ---- web ----
    @web.middleware
    async def _auth(self, request: web.Request, handler):
        pw = self.settings.password
        if pw and request.path.startswith("/api/"):
            given = request.headers.get("X-Password", "")
            if not hmac.compare_digest(given.encode(), pw.encode()):
                return web.json_response({"error": "unauthorized"}, status=401)
        if request.method == "POST":  # anti-CSRF: só aceita requisições do mesmo origin
            origin = request.headers.get("Origin")
            if origin and origin.split("://", 1)[-1] != request.host:
                return web.json_response({"error": "bad origin"}, status=403)
        return await handler(request)

    def make_web(self) -> web.Application:
        app = web.Application(middlewares=[self._auth])
        r = app.router
        r.add_get("/", lambda req: web.FileResponse(STATIC / "index.html"))
        r.add_get("/i18n.json", lambda req: web.FileResponse(STATIC / "i18n.json"))
        r.add_get("/api/state", self.h_state)
        r.add_post("/api/login", self.h_login)
        r.add_post("/api/account", self.h_account)
        r.add_post("/api/token", self.h_token)
        r.add_post("/api/logout", self.h_logout)
        r.add_post("/api/switch", self.h_switch)
        r.add_post("/api/telegram", self.h_telegram)
        r.add_post("/api/pause", self.h_pause)
        r.add_post("/api/restart", self.h_restart)
        r.add_get("/api/channels", self.h_channels)
        r.add_get("/api/diagnose", self.h_diagnose)
        r.add_post("/api/open-data", self.h_open_data)
        r.add_get("/api/settings", self.h_get_settings)
        r.add_post("/api/settings", self.h_set_settings)
        r.add_post("/api/refresh", self.h_refresh)

        async def on_start(_):
            await self.start()

        async def on_stop(_):
            await self.stop()

        app.on_startup.append(on_start)
        app.on_cleanup.append(on_stop)
        return app

    def _miner(self, req_json: dict) -> Miner:
        m = self.miners.get(str(req_json.get("account", "")))
        if not m:
            raise web.HTTPNotFound(text="conta inexistente")
        return m

    async def h_state(self, req):
        return web.json_response({
            "version": __version__, "data_dir": str(self.root), "manifest": self.manifest.updated, "update": self.update_info, "alerts": self.watchdog.snapshot(),
            "accounts": [m.snapshot() for m in self.miners.values()],
        })

    async def h_login(self, req):
        m = self._miner(await req.json())
        m.begin_login()
        return web.json_response({"ok": True})

    async def h_account(self, req):
        j = await req.json()
        name = str(j.get("name", ""))
        if not NAME_RE.match(name):
            return web.json_response({"error": "nome inválido (letras, números, - e _)"}, status=400)
        self.add_account(name).begin_login()
        return web.json_response({"ok": True})

    async def h_switch(self, req):
        d = await req.json()
        login = str(d.get("login") or "").strip().lower().lstrip("@")
        if not login.replace("_", "").isalnum() or len(login) > 30:
            return web.json_response({"error": "canal inválido"}, status=400)
        self._miner(d).switch(login, str(d.get("game") or ""))
        return web.json_response({"ok": True})

    async def h_logout(self, req):
        self._miner(await req.json()).logout()
        return web.json_response({"ok": True})

    async def h_token(self, req):
        j = await req.json()
        ok = await self._miner(j).submit_token(str(j.get("token", "")))
        return web.json_response({"ok": ok} if ok else {"error": "não achei um token válido no texto"},
                                 status=200 if ok else 400)

    async def h_diagnose(self, req):
        from . import diagnose
        res = await diagnose.run(self)
        worst = "bad" if any(x["status"] == "bad" for x in res) else "warn" if any(x["status"] == "warn" for x in res) else "ok"
        return web.json_response({"overall": worst, "checks": res})

    async def h_channels(self, req):
        """Canais ao vivo com drops de um jogo (para escolher favoritos/bloqueados)."""
        game = req.query.get("game", "").casefold()
        for m in self.miners.values():
            for c in m.campaigns:
                if c.game.casefold() == game and c.slug:
                    try:
                        r = await m.gql.run("GameDirectory", slug=c.slug)
                    except Exception as e:  # noqa: BLE001
                        return web.json_response({"error": str(e)}, status=502)
                    edges = (((r.get("data") or {}).get("game") or {}).get("streams") or {}).get("edges") or []
                    out = []
                    for e in edges:
                        n = e.get("node") or {}
                        b = n.get("broadcaster") or {}
                        if b.get("login"):
                            out.append({"login": b["login"].lower(), "name": b.get("displayName") or b["login"],
                                        "viewers": n.get("viewersCount", 0), "title": n.get("title") or ""})
                    return web.json_response({"channels": out})
        return web.json_response({"channels": []})

    async def h_open_data(self, req):
        """Abre a pasta de dados no explorador de arquivos (só quando o painel é local)."""
        import os
        import subprocess
        import sys
        if self.settings.host not in ("127.0.0.1", "localhost", "::1") or req.remote not in ("127.0.0.1", "::1"):
            return web.json_response({"error": "só disponível no próprio computador"}, status=403)
        path = str(self.root)
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return web.json_response({"ok": True, "path": path})

    async def h_pause(self, req):
        j = await req.json()
        self._miner(j).pause(int(j.get("minutes", 0)))
        return web.json_response({"ok": True})

    async def h_restart(self, req):
        j = await req.json()
        ms = [self._miner(j)] if j.get("account") else list(self.miners.values())
        await asyncio.gather(*(m.restart() for m in ms))
        return web.json_response({"ok": True})

    async def h_get_settings(self, req):
        d = self.settings.__dict__.copy()
        d["password"] = "***" if d["password"] else ""
        return web.json_response(d)

    async def h_set_settings(self, req):
        patch = await req.json()
        if patch.get("password") == "***":
            patch.pop("password")
        self.settings.apply(patch)
        self.settings.save(self.settings_path)
        return web.json_response({"ok": True})

    async def h_refresh(self, req):
        changed = await self.refresh_manifest()
        for m in self.miners.values():
            m._last_camp = 0
            m._wake.set()
        return web.json_response({"manifest_changed": changed, "manifest": self.manifest.updated})


def _port_busy(host: str, port: int) -> bool:
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1" if host in ("0.0.0.0", "localhost") else host, port)) == 0


def run_server(host: str | None, port: int | None, open_browser: bool = True) -> None:
    app = App()
    s = app.settings
    host = host or s.host
    port = port or s.port
    local = host in ("127.0.0.1", "localhost", "::1")
    if not local and not s.password:
        raise SystemExit("Por segurança, defina uma senha em settings.json ('password') "
                         "antes de expor o painel fora do localhost.")
    if _port_busy(host, port):                      # já está rodando: só abre o painel
        print(f"Tosco Twitch Drops Mine já está aberto em http://127.0.0.1:{port}")
        if open_browser:
            webbrowser.open(f"http://127.0.0.1:{port}", new=2)
        return
    print("=" * 56)
    print(f"  Tosco Twitch Drops Mine v{__version__}")
    print("  Farm de drops da Twitch (twitch.tv)")
    print(f"  Painel: http://127.0.0.1:{port}")
    print("  Deixe esta janela aberta enquanto minera.")
    print("  Para parar: feche esta janela (ou Ctrl+C).")
    print("=" * 56)
    if open_browser and local:
        async def _open(_):
            asyncio.get_running_loop().call_later(1.0, webbrowser.open, f"http://127.0.0.1:{port}", 2)
        web_app = app.make_web()
        web_app.on_startup.append(_open)
    else:
        web_app = app.make_web()
    web.run_app(web_app, host=host, port=port, print=None, access_log=None)
