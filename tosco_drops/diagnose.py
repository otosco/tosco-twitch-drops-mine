"""Auto-diagnóstico: testa cada peça e diz o que fazer quando algo falha."""
from __future__ import annotations

import asyncio
import os
import platform
import shutil
import sys
import time
from typing import Any

import aiohttp

from . import __version__
from .auth import find_browser, validate
from .models import in_mining_hours  # noqa: F401  (garante import do pacote)

OK, WARN, BAD = "ok", "warn", "bad"


def _r(status: str, title: str, detail: str, fix: str = "") -> dict:
    return {"status": status, "title": title, "detail": detail, "fix": fix}


async def _timed(coro) -> tuple[Any, float]:
    t = time.perf_counter()
    try:
        return await coro, (time.perf_counter() - t) * 1000
    except Exception as e:  # noqa: BLE001
        return e, (time.perf_counter() - t) * 1000


async def run(app) -> list[dict]:
    out: list[dict] = []
    s: aiohttp.ClientSession = app.session

    out.append(_r(OK, "Sistema", f"v{__version__} · Python {platform.python_version()} · {platform.system()} {platform.release()}"))

    # pasta de dados gravável
    try:
        p = app.root / ".diag"
        p.write_text("x")
        p.unlink()
        free = shutil.disk_usage(app.root).free // 2**20
        out.append(_r(OK if free > 50 else WARN, "Pasta de dados", f"{app.root} (gravável, {free} MB livres)",
                      "" if free > 50 else "Pouco espaço em disco."))
    except OSError as e:
        out.append(_r(BAD, "Pasta de dados", f"Não consigo gravar em {app.root}: {e}",
                      "Rode o programa como usuário normal ou defina TOSCO_DATA para outra pasta."))

    # internet + Twitch
    async def head(url):
        async with s.get(url, timeout=aiohttp.ClientTimeout(total=10)) as r:
            return r.status
    for name, url in (("Internet", "https://www.gstatic.com/generate_204"), ("Twitch (site)", "https://www.twitch.tv"),
                      ("Twitch (API)", "https://gql.twitch.tv/gql"), ("GitHub (atualizações)", "https://raw.githubusercontent.com")):
        res, ms = await _timed(head(url))
        if isinstance(res, Exception):
            out.append(_r(BAD if name != "GitHub (atualizações)" else WARN, name, f"Sem resposta ({type(res).__name__})",
                          "Verifique internet, firewall, VPN ou antivírus bloqueando o programa."))
        else:
            out.append(_r(OK, name, f"respondeu {res} em {ms:.0f} ms"))

    # hashes
    m = app.manifest
    ops = len(getattr(m, "data", {}).get("operations", {})) if hasattr(m, "data") else 0
    out.append(_r(OK if ops else BAD, "Hashes da Twitch", f"manifesto de {m.updated}, {ops} operações",
                  "" if ops else "Reinstale ou clique em 'Atualizar hashes'."))

    # navegador para login
    b = find_browser()
    out.append(_r(OK if b else WARN, "Navegador para login", b or "Nenhum Chrome/Edge/Brave encontrado",
                  "" if b else "Instale o Edge/Chrome ou use o modo manual (colar a URL do login)."))

    # porta / acesso
    out.append(_r(OK, "Painel", f"{app.settings.host}:{app.settings.port}" + (" · com senha" if app.settings.password else ""),
                  "" if app.settings.host in ("127.0.0.1", "localhost") or app.settings.password
                  else "Exposto na rede sem senha: defina uma senha nos Ajustes."))

    # por conta
    for name, mi in app.miners.items():
        tag = f"Conta «{mi.account.login or name}»"
        if not mi.account.access_token:
            out.append(_r(BAD, tag, "Sem login", "Clique em 'Entrar na Twitch'."))
            continue
        info, ms = await _timed(validate(s, mi.account.access_token))
        if isinstance(info, Exception) or not info:
            out.append(_r(BAD, tag, "Token recusado pela Twitch", "Use ⇄ Contas → 'Entrar com outra conta da Twitch' para refazer o login."))
            continue
        out.append(_r(OK, tag + " · login", f"token válido ({ms:.0f} ms)"))
        camps = mi.campaigns
        linked = [c for c in camps if c.linked]
        if not camps:
            out.append(_r(WARN, tag + " · campanhas", "Nenhuma campanha carregada ainda", "Aguarde 1 minuto ou clique em Atualizar."))
        else:
            out.append(_r(OK if linked else WARN, tag + " · jogos",
                          f"{len(camps)} campanhas, {len(linked)} com conta vinculada",
                          "" if linked else "Vincule contas de jogos na aba Jogos → Precisa vincular."))
        out.append(_r({"mining": OK, "idle": OK, "paused": WARN}.get(mi.status, WARN), tag + " · estado", f"{mi.status}"
                      + (f" · assistindo {mi.current.get('channel')}" if mi.current else ""),
                      "" if mi.status in ("mining", "idle") else "Veja a saída no Início."))
        if linked and mi.status == "mining" and not mi.current:
            out.append(_r(WARN, tag + " · canal", "Minerando mas sem canal ao vivo",
                          "Nenhum canal com drops ao vivo agora; o bot tenta de novo sozinho em até 5 min."))
    return out
