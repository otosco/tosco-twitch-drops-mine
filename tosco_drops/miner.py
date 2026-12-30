"""Mineração de uma conta: escolhe campanha, escolhe canal, envia heartbeat sem vídeo, resgata."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from datetime import datetime
from typing import Any, Awaitable, Callable

import aiohttp

from . import auth
from .config import Account, Settings
from .gql import AuthError, GQLClient, GQLError, IntegrityError, Manifest, StaleOperation
from .models import (Campaign, campaign_from_json, in_mining_hours, now_utc,
                     rank_campaigns)

log = logging.getLogger("tosco")
WATCH_EVERY = 20          # s entre heartbeats
INVENTORY_EVERY = 300     # s
CAMPAIGNS_EVERY = 1800    # s
MAX_BAD_CHANNELS = 50


class Miner:
    def __init__(self, root, account: Account, settings: Settings, manifest: Manifest,
                 session: aiohttp.ClientSession, notify: Callable[[str], Awaitable[None]],
                 refresh_manifest: Callable[[], Awaitable[bool]]):
        self.root, self.account, self.settings = root, account, settings
        self.manifest, self.session = manifest, session
        self.notify, self.refresh_manifest = notify, refresh_manifest
        self.gql = GQLClient(session, manifest, account.access_token, account.device_id)
        self.status = "starting"
        self.paused_until = 0.0
        self.logs: deque[dict] = deque(maxlen=300)
        self.channels: list[dict] = []              # canais ao vivo com drops (p/ UI)
        self._hist_path = root / f"history_{account.name}.json"
        try:
            self.history: list[dict] = json.loads(self._hist_path.read_text("utf8"))
        except (OSError, ValueError):
            self.history = []
        self.campaigns: list[Campaign] = []
        self.current: dict[str, Any] = {}          # canal/campanha/drop atuais p/ UI
        self.login_info: dict[str, Any] | None = None
        self._task: asyncio.Task | None = None
        self._login_task: asyncio.Task | None = None
        self._manual: asyncio.Future | None = None
        self._wake = asyncio.Event()
        self.forced: tuple[str, str] | None = None     # (canal, jogo) escolhido à mão
        self._switch = False
        self._nochan: dict[str, float] = {}         # campanha -> ignorar até (sem canal ao vivo)
        self._bad: dict[str, float] = {}            # canal -> ignorar até
        self._stream_urls: dict[str, str] = {}
        self._seen_login = ""                       # canal a que _seen_chunks se refere
        self._seen_chunks: set[str] = set()         # segmentos já "assistidos" (HEAD 200)
        self._last_inv = self._last_camp = 0.0

    # ---------- util ----------
    def say(self, msg: str, level: str = "info") -> None:
        self.logs.append({"t": time.strftime("%H:%M:%S"), "level": level, "msg": msg})
        getattr(log, "warning" if level == "warn" else level, log.info)(f"[{self.account.name}] {msg}")

    def start(self) -> None:
        if not self._task or self._task.done():
            self._task = asyncio.create_task(self._main(), name=f"miner-{self.account.name}")

    async def stop(self) -> None:
        for t in (self._task, self._login_task):
            if t:
                t.cancel()
        await asyncio.gather(*(t for t in (self._task, self._login_task) if t), return_exceptions=True)

    def _ranked(self, now) -> list[Campaign]:
        ranked = rank_campaigns(self.campaigns, self.settings, now)
        if self.forced:
            g = self.forced[1].casefold()
            ranked.sort(key=lambda c: c.game.casefold() != g)       # jogo do canal escolhido primeiro
        return ranked

    def switch(self, login: str, game: str) -> None:
        """Troca manual: passa a assistir este canal assim que possível."""
        self.forced = (login.lower(), game)
        self._bad.pop(login.lower(), None)
        self._nochan.clear()
        self._switch = True
        self.say(f"Troca manual: indo para {login}")
        self._wake.set()

    async def restart(self) -> None:
        """Reinicia só a mineração desta conta (login e histórico são mantidos)."""
        await self.stop()
        self.forced = None
        self._bad.clear()
        self._nochan.clear()
        self._stream_urls.clear()
        self._seen_login, self._seen_chunks = "", set()
        self._switch = False
        self._last_inv = self._last_camp = 0.0
        self.paused_until = 0.0
        self.current = {}
        self.status = "starting"
        self._wake = asyncio.Event()
        self.say("Mineração reiniciada")
        self.start()

    def pause(self, minutes: int) -> None:
        self.paused_until = time.time() + minutes * 60 if minutes > 0 else 0.0
        self._wake.set()

    def snapshot(self) -> dict:
        now = now_utc()
        return {"name": self.account.name, "login": self.account.login,
                "status": ("paused" if self.paused_until > time.time() and self.status != "login_required"
                           else "loading" if self.status == "paused" else self.status),
                "paused": self.paused_until > time.time(),
                "paused_until": self.paused_until if self.paused_until > time.time() else 0, "current": self.current,
                "login_info": self.login_info, "channels": self.channels, "history": self.history[:100],
                "queue": [{"game": c.game, "name": c.name, "box": c.to_json(now)["box"],
                           "minutes_left": c.minutes_left(now),
                           "drop": (c.pending(now)[0].to_json() if c.pending(now) else None)}
                          for c in rank_campaigns(self.campaigns, self.settings, now)[:8]],
                "campaigns": [c.to_json(now) for c in self.campaigns],
                "logs": list(self.logs)[-80:]}

    # ---------- login ----------
    def begin_login(self) -> None:
        if self._login_task and not self._login_task.done():
            return
        self._login_task = asyncio.create_task(self._login_flow())

    async def _login_flow(self) -> None:
        self.status = "login_required"
        self.login_info = {"mode": "browser", "url": auth.login_url(self.manifest)}
        try:
            try:
                self.say("Abrindo o navegador: faça login na Twitch na janela que abrir.")
                tok = await auth.browser_token(self.manifest)
            except RuntimeError as e:
                self.say(f"Navegador automático indisponível ({e}). Use o modo manual.", "warn")
                self.login_info["mode"] = "manual"
                self._manual = asyncio.get_running_loop().create_future()
                tok = await asyncio.wait_for(self._manual, timeout=900)
            if not tok:
                self.say("Login cancelado ou janela fechada.", "warn")
                return
            await self._set_token(tok)
            self.say(f"Login ok: {self.account.login}")
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            self.say(f"Erro no login: {e}", "error")
        finally:
            self.login_info = None
            self._manual = None
            self._wake.set()

    def logout(self) -> None:
        """Desconecta: apaga o token e para de minerar (para trocar de conta da Twitch)."""
        self.account.access_token = ""
        self.account.user_id = self.account.login = ""
        self.account.save(self.root)
        self.gql.token = ""
        self.campaigns, self.channels, self.current = [], [], {}
        self.status = "login_required"
        self.say("Desconectado. Entre com outra conta quando quiser.")
        self._wake.set()

    async def submit_token(self, text: str) -> bool:
        """Login manual: usuário cola a URL final ou o token."""
        tok = auth.extract_token(text)
        if not tok:
            return False
        if self._manual and not self._manual.done():
            self._manual.set_result(tok)
        else:
            await self._set_token(tok)
            self._wake.set()
        return True

    async def _set_token(self, tok: str) -> None:
        a = self.account
        info = await auth.validate(self.session, tok)
        if not info:
            raise AuthError("token não validou")
        if info.get("client_id") != self.manifest.client["client_id"]:
            raise AuthError("token de outro client_id; faça o login por aqui")
        a.access_token = tok
        a.user_id, a.login = str(info["user_id"]), info.get("login", "")
        a.save(self.root)
        self.gql.token = tok

    async def _ensure_auth(self) -> bool:
        a = self.account
        if a.access_token:
            info = await auth.validate(self.session, a.access_token)
            if info and info.get("client_id") == self.manifest.client["client_id"]:
                a.user_id, a.login = str(info["user_id"]), info.get("login", "")
                self.gql.token = a.access_token
                return True
            a.access_token = ""            # token inválido/de outro client: precisa relogar
        self.status = "login_required"
        return False

    # ---------- loop principal ----------
    async def _main(self) -> None:
        backoff = 5
        while True:
            try:
                if not await self._ensure_auth():
                    await self._sleep(15)
                    continue
                await self._cycle()
                backoff = 5
            except asyncio.CancelledError:
                raise
            except AuthError:
                self.say("Sessão expirou: faça login novamente.", "warn")
                self.account.access_token = ""
                self.status = "login_required"
                await self.notify(f"[{self.account.name}] sessão expirou, faça login de novo")
                await self._sleep(30)
            except StaleOperation as e:
                self.say(f"Hash da Twitch mudou ({e}). Buscando manifesto novo…", "warn")
                if not await self.refresh_manifest():
                    self.status = "needs_update"
                    self.say("Nenhum manifesto novo ainda. Tentando de novo em 10 min.", "error")
                    await self._sleep(600)
            except IntegrityError as e:
                self.status = "integrity"
                self.say(f"Twitch exigiu verificação anti-bot: {e}. Aguardando 30 min.", "error")
                await self._sleep(1800)
            except (aiohttp.ClientError, asyncio.TimeoutError, GQLError) as e:
                self.say(f"Erro de rede/API: {e}. Retry em {backoff}s", "warn")
                await self._sleep(backoff)
                backoff = min(backoff * 2, 300)
            except Exception as e:  # noqa: BLE001
                log.exception("erro inesperado")
                self.say(f"Erro inesperado: {e!r}", "error")
                await self._sleep(backoff)
                backoff = min(backoff * 2, 300)

    async def _sleep(self, s: float) -> None:
        self._wake.clear()
        try:
            await asyncio.wait_for(self._wake.wait(), timeout=s)
        except asyncio.TimeoutError:
            pass

    async def _cycle(self) -> None:
        if self.paused_until > time.time():
            self.status, self.current = "paused", {}
            return await self._sleep(15)
        if not in_mining_hours(self.settings, datetime.now()):
            self.status, self.current = "outside_hours", {}
            return await self._sleep(60)

        mono = time.monotonic()
        if mono - self._last_camp > CAMPAIGNS_EVERY or not self.campaigns:
            await self._load_campaigns()
            self._last_camp = self._last_inv = time.monotonic()
        elif mono - self._last_inv > INVENTORY_EVERY:
            await self._refresh_progress()
            self._last_inv = time.monotonic()
        await self._claim_ready()

        now = now_utc()
        ranked = self._ranked(now)
        if not ranked:
            self.status, self.current = "idle", {}
            self.say("Nada para minerar agora. Verificando de novo em 5 min.")
            self._last_camp = 0 if not self.campaigns else self._last_camp
            return await self._sleep(300)

        for camp in ranked:
            if self._nochan.get(camp.id, 0) > time.time():
                continue
            ch = await self._pick_channel(camp)
            if ch:
                await self._watch(camp, ch)
                return
            self._nochan[camp.id] = time.time() + 300
        self.status, self.current = "no_channel", {}
        self.say("Há campanhas, mas nenhum canal ao vivo com drops. Tentando em 2 min.")
        await self._sleep(120)

    # ---------- dados ----------
    async def _inventory(self) -> tuple[list[dict], dict[str, dict]]:
        d = await self.gql.run("Inventory")
        inv = ((d.get("data") or {}).get("currentUser") or {}).get("inventory") or {}
        in_prog = inv.get("dropCampaignsInProgress") or []
        progress = {td["id"]: td.get("self") or {} for c in in_prog for td in c.get("timeBasedDrops") or []}
        return in_prog, progress

    async def _load_campaigns(self) -> None:
        self.status = "loading"
        _, progress = await self._inventory()
        d = await self.gql.run("Campaigns")
        listing = ((d.get("data") or {}).get("currentUser") or {}).get("dropCampaigns") or []
        out: list[Campaign] = []
        active = [c for c in listing if c.get("status") == "ACTIVE"]
        self.say(f"{len(active)} campanhas ativas na Twitch, carregando detalhes…")
        for i, c in enumerate(active, 1):
            if i % 10 == 0:
                self.say(f"…{i}/{len(active)}")
            det = await self.gql.run("CampaignDetails", channelLogin=self.account.user_id, dropID=c["id"])
            full = ((det.get("data") or {}).get("user") or {}).get("dropCampaign")
            if full:
                camp = campaign_from_json(full, progress)
                camp.box_url = ((c.get("game") or {}).get("boxArtURL") or camp.box_url)
                out.append(camp)
        self.campaigns = out
        self.say(f"{len(out)} campanhas ativas carregadas")

    async def _refresh_progress(self) -> None:
        _, progress = await self._inventory()
        for c in self.campaigns:
            for d in c.drops:
                if d.id in progress:
                    me = progress[d.id]
                    d.current = int(me.get("currentMinutesWatched", d.current))
                    d.claimed = bool(me.get("isClaimed", d.claimed))
                    d.instance_id = me.get("dropInstanceID") or d.instance_id

    async def _claim_ready(self) -> None:
        for c in self.campaigns:
            for d in c.drops:
                if d.claimable:
                    await self._claim(c, d)

    async def _claim(self, c: Campaign, d) -> None:
        r = await self.gql.run("ClaimDrop", input={"dropInstanceID": d.instance_id})
        status = (((r.get("data") or {}).get("claimDropRewards") or {}).get("status")) or ""
        if status in ("ELIGIBLE_FOR_ALL", "DROP_INSTANCE_ALREADY_CLAIMED") or not r.get("errors"):
            d.claimed = True
            self.history.insert(0, {"ts": time.time(), "game": c.game, "campaign": c.name,
                                    "drop": d.name, "benefit": d.benefit or d.name, "image": d.image})
            del self.history[500:]
            try:
                from .config import atomic_write
                atomic_write(self._hist_path, json.dumps(self.history, ensure_ascii=False))
            except OSError:
                pass
            self.say(f"🎁 Resgatado: {d.benefit or d.name} ({c.game})")
            await self.notify(f"🎁 [{self.account.name}] {d.benefit or d.name} — {c.game}")
        else:
            self.say(f"Falha ao resgatar {d.name}: {status}", "warn")

    # ---------- canais ----------
    def _ok_channel(self, login: str) -> bool:
        s = self.settings
        if login in {b.casefold() for b in s.blocked_channels}:
            return False
        return self._bad.get(login, 0) < time.time()

    async def _stream(self, login: str) -> dict | None:
        d = await self.gql.run("GetStreamInfo", channel=login)
        u = (d.get("data") or {}).get("user") or {}
        if not u.get("stream"):
            return None
        return {"id": str(u["id"]), "login": login, "title": ((u.get("broadcastSettings") or {}).get("title") or ""),
                "game": (((u.get("broadcastSettings") or {}).get("game") or {}).get("displayName") or ""),
                "viewers": (u.get("stream") or {}).get("viewersCount", 0)}

    async def _pick_channel(self, camp: Campaign) -> dict | None:
        s = self.settings
        fav = [f.casefold() for f in s.favorite_channels]
        cands: list[str] = []
        if camp.acl:
            cands = [c["login"] for c in camp.channels]
        else:
            r = await self.gql.run("GameDirectory", slug=camp.slug)
            edges = (((r.get("data") or {}).get("game") or {}).get("streams") or {}).get("edges") or []
            cands = [e["node"]["broadcaster"]["login"].casefold() for e in edges
                     if (e.get("node") or {}).get("broadcaster")]
        cands = [c for c in cands if self._ok_channel(c)]
        forced = self.forced[0] if self.forced and self.forced[1].casefold() == camp.game.casefold() else ""
        if forced and forced not in cands:
            cands.insert(0, forced)
        cands.sort(key=lambda c: (c != forced, c not in fav))          # favoritos primeiro, mantém ordem da Twitch
        if s.only_favorites:
            cands = [c for c in cands if c in fav]
        found: list[dict] = []
        for login in cands[:15]:
            st = await self._stream(login)
            if st and (camp.acl or st["game"].casefold() == camp.game.casefold()):
                found.append(st)
                if len(found) >= 8:
                    break
            else:
                self._bad[login] = time.time() + 600
        self.channels = [{"login": f["login"], "viewers": f["viewers"], "game": f["game"],
                          "title": f["title"]} for f in found]
        if forced and not any(f["login"].casefold() == forced for f in found):
            self.say(f"{forced} não está ao vivo com drops; voltando ao automático", "warn")
            self.forced = None
        return found[0] if found else None

    # ---------- assistir (sem vídeo) ----------
    async def _stream_url(self, login: str) -> str | None:
        if login in self._stream_urls:
            return self._stream_urls[login]
        d = await self.gql.run("PlaybackAccessToken", login=login)
        tok = (d.get("data") or {}).get("streamPlaybackAccessToken")
        if not tok:
            return None
        url = f"https://usher.ttvnw.net/api/channel/hls/{login}.m3u8"
        async with self.session.get(url, params={"sig": tok["signature"], "token": tok["value"]},
                                    headers={"User-Agent": self.manifest.client["user_agent"]}) as r:
            if r.status != 200:
                return None
            text = await r.text()
        lines = [l for l in text.strip().split("\n") if l.startswith("http")]
        if not lines:
            return None
        self._stream_urls[login] = lines[-1]              # última = menor qualidade (menos banda)
        return lines[-1]

    async def _heartbeat(self, login: str) -> bool:
        url = await self._stream_url(login)
        if not url:
            return False
        async with self.session.get(url, headers={"Connection": "close"}) as r:
            if r.status >= 400:
                self._stream_urls.pop(login, None)
                return False
            body = await r.text()
        if body.lstrip().startswith(("{", "[")):          # erro em JSON
            self._stream_urls.pop(login, None)
            return False
        chunks = [l for l in body.strip().split("\n") if l.startswith("http")]
        if not chunks:
            return False
        # HEAD em TODOS os segmentos novos (~10 a cada 20 s). Só no último não basta: a Twitch
        # respondia 200, mas parava de creditar os minutos do drop.
        if self._seen_login != login:
            self._seen_login, self._seen_chunks = login, set()
        ok = True
        for chunk in chunks:
            if chunk in self._seen_chunks:
                continue
            async with self.session.head(chunk) as r:
                if r.status == 200:
                    self._seen_chunks.add(chunk)
                else:
                    ok = False
        self._seen_chunks.intersection_update(chunks)      # só o que ainda está na playlist: memória limitada
        return ok

    async def _watch(self, camp: Campaign, ch: dict) -> None:
        login = ch["login"]
        self.status = "mining"
        self.say(f"⛏ Minerando {camp.game} em {login} ({ch['viewers']} viewers)")
        last_check = time.monotonic()
        fails = 0
        started = time.monotonic()
        first = next((d for d in camp.pending(now_utc())), None)
        if first:
            self.current = {"campaign": camp.name, "game": camp.game, "channel": login,
                            "viewers": ch.get("viewers", 0), "title": ch.get("title", ""),
                            "drop": first.to_json(), "since": time.time(),
                            "campaign_end": camp.end.isoformat() if camp.end.year < 9999 else None}
        while True:
            if self.paused_until > time.time() or not in_mining_hours(self.settings, datetime.now()):
                return
            if self._switch:
                self._switch = False
                return
            ok = await self._heartbeat(login)
            fails = 0 if ok else fails + 1
            if fails >= 3:
                self.say(f"{login} caiu/offline, trocando de canal", "warn")
                self._bad[login] = time.time() + 900
                self._stream_urls.pop(login, None)
                return
            if time.monotonic() - last_check >= 60:
                last_check = time.monotonic()
                # o streamer pode ter saído do jogo (ou ficado offline): sem isso os minutos não contam
                st = await self._stream(login)
                if not st or (not camp.acl and st["game"].casefold() != camp.game.casefold()):
                    why = "ficou offline" if not st else f"mudou para «{st['game']}»"
                    self.say(f"{login} {why}; trocando de canal", "warn")
                    self._bad[login] = time.time() + 900
                    self._stream_urls.pop(login, None)
                    if self.forced and self.forced[0] == login:
                        self.forced = None
                    return
                cur = await self.gql.run("CurrentDrop", channelID=ch["id"])
                sess = ((cur.get("data") or {}).get("currentUser") or {}).get("dropCurrentSession") or {}
                for d in camp.drops:
                    if d.id == sess.get("dropID"):
                        d.current = int(sess.get("currentMinutesWatched", d.current))
                        self.current.update({"campaign": camp.name, "game": camp.game, "channel": login,
                                             "drop": d.to_json()})
                await self._claim_ready()
                if self._last_camp == 0:          # pedido de recarregar (ex.: acabou de vincular conta)
                    self.say("Recarregando campanhas…")
                    return
                # reavalia: ainda é a melhor campanha? acabou?
                ranked = [c for c in self._ranked(now_utc())
                          if self._nochan.get(c.id, 0) <= time.time() or c.id == camp.id]
                if not ranked or ranked[0].id != camp.id or not camp.eligible(now_utc()):
                    self.say("Reavaliando campanhas…")
                    return
                if time.monotonic() - self._last_inv > INVENTORY_EVERY:
                    await self._refresh_progress()
                    self._last_inv = time.monotonic()
                    # dropCurrentSession pode apontar um drop de OUTRA campanha (o painel ficaria
                    # parado); o inventário é a fonte confiável dos minutos desta.
                    nxt = next((d for d in camp.pending(now_utc())), None)
                    if nxt:
                        self.current["drop"] = nxt.to_json()
            await self._sleep(WATCH_EVERY)
