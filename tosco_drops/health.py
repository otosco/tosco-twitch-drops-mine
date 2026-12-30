"""Vigia em segundo plano: detecta problemas e avisa (painel + Discord/ntfy), uma vez por problema."""
from __future__ import annotations

import asyncio
import logging
import time

import aiohttp

log = logging.getLogger("tosco.health")
INTERVAL = 60
STUCK_AFTER = 12 * 60       # progresso parado
HEAL_EVERY = 30 * 60        # intervalo mínimo entre reinícios automáticos
NOCHAN_AFTER = 10 * 60      # sem canal ao vivo
UPDATE_AFTER = 3 * 60       # hashes velhos sem se curar


class Watchdog:
    def __init__(self, app):
        self.app = app
        self.alerts: dict[str, dict] = {}
        self._since: dict[str, float] = {}      # condição -> desde quando
        self._progress: dict[str, tuple] = {}   # conta -> (assinatura, desde)
        self._net_fail = 0
        self._healed: dict[str, float] = {}     # conta -> último reinício automático

    def snapshot(self) -> list[dict]:
        return sorted(self.alerts.values(), key=lambda a: a["since"])

    async def _net_ok(self) -> bool:
        try:
            async with self.app.session.get("https://www.twitch.tv", timeout=aiohttp.ClientTimeout(total=8)) as r:
                return r.status < 500
        except Exception:  # noqa: BLE001
            return False

    def _hold(self, key: str, active: bool, after: float = 0) -> bool:
        """True quando a condição persiste há 'after' segundos."""
        if not active:
            self._since.pop(key, None)
            return False
        t0 = self._since.setdefault(key, time.time())
        return time.time() - t0 >= after

    async def check(self) -> dict[str, dict]:
        now = time.time()
        found: dict[str, dict] = {}

        def add(key, level, title, fix):
            found[key] = {"id": key, "level": level, "title": title, "fix": fix,
                          "since": self.alerts.get(key, {}).get("since", now)}

        self._net_fail = 0 if await self._net_ok() else self._net_fail + 1
        if self._net_fail >= 2:
            add("net", "bad", "Sem conexão com a Twitch", "Verifique internet, VPN ou firewall. O bot retoma sozinho quando voltar.")
            return found  # o resto não faz sentido sem rede

        for name, m in self.app.miners.items():
            who = m.account.login or name
            st = m.status
            if self._hold(f"{name}:login", st == "login_required" and bool(m.account.access_token or m.account.login)):
                add(f"{name}:login", "bad", f"Conta «{who}» desconectada", "Clique em 'Entrar na Twitch' (⇄ Contas) para refazer o login.")
            if self._hold(f"{name}:upd", st == "needs_update", UPDATE_AFTER):
                add(f"{name}:upd", "bad", "Hashes da Twitch desatualizados", "Ajustes → Auto-diagnóstico, ou baixe a versão nova em Releases.")
            if self._hold(f"{name}:int", st == "integrity"):
                add(f"{name}:int", "warn", f"«{who}»: a Twitch pediu verificação anti-bot", "O bot espera 30 min sozinho. Abra a Twitch no navegador e assista um pouco, se persistir.")
            if self._hold(f"{name}:nochan", st == "no_channel", NOCHAN_AFTER):
                add(f"{name}:nochan", "warn", f"«{who}»: nenhum canal ao vivo com drops", "Normal em horários vazios. Libere mais jogos em Ajustes ou aguarde.")
            # progresso parado
            cur = m.current or {}
            d = cur.get("drop") or {}
            sig = (cur.get("channel"), d.get("id"), d.get("current"))
            if st == "mining" and cur and not m.paused_until > now:
                old = self._progress.get(name)
                if not old or old[0] != sig:
                    self._progress[name] = (sig, now)
                elif now - old[1] >= STUCK_AFTER:
                    add(f"{name}:stuck", "warn", f"«{who}»: o progresso não anda há {int((now - old[1]) / 60)} min",
                        "O bot reiniciou a mineração sozinho; se continuar, rode o Auto-diagnóstico.")
                    if now - self._healed.get(name, 0) >= HEAL_EVERY:      # auto-cura (no máx. 1x a cada 30 min)
                        self._healed[name] = now
                        m.say("Watchdog: progresso parado, reiniciando a mineração", "warn")
                        asyncio.create_task(m.restart())
            else:
                self._progress.pop(name, None)
        return found

    async def loop(self) -> None:
        await asyncio.sleep(90)  # dá tempo de a mineração começar
        while True:
            try:
                found = await self.check()
                for k, a in found.items():
                    if k not in self.alerts:
                        icon = "🔴" if a["level"] == "bad" else "🟠"
                        await self.app.notify(f"{icon} {a['title']}. {a['fix']}")
                for k, a in list(self.alerts.items()):
                    if k not in found:
                        await self.app.notify(f"✅ Resolvido: {a['title']}")
                self.alerts = found
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("vigia falhou")
            await asyncio.sleep(INTERVAL)
