"""Login na Twitch.

A Twitch só libera a API de drops para tokens obtidos pelo fluxo "implícito" do
app Android (o mesmo que o DevilXD usa). O token de login por código (TV) autentica
mas recebe `dropCampaigns: null`. Por isso:

1. Abrimos um navegador real (Chrome/Edge/Brave, perfil limpo e temporário) na página
   de login da Twitch. Você loga normalmente (senha + 2FA) NA PÁGINA DA TWITCH.
2. A Twitch redireciona para twitch.tv/#access_token=...; lemos só o token da URL.
3. Se o navegador automático falhar, dá para colar o token/URL manualmente.

O app nunca vê nem guarda sua senha.
"""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import time
from pathlib import Path

import aiohttp

from .gql import Manifest

VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
_TOKEN_RE = re.compile(r"access_token=([A-Za-z0-9]{20,64})")
_RAW_RE = re.compile(r"^[A-Za-z0-9]{20,64}$")


def login_url(manifest: Manifest) -> str:
    cid = manifest.client["client_id"]
    return (
        f"https://www.twitch.tv/login?client_id={cid}&"
        f"redirect_params=client_id%3D{cid}%26"
        "redirect_uri%3Dhttps%253A%252F%252Fwww.twitch.tv%252F%26response_type%3Dtoken"
    )


def extract_token(text: str) -> str | None:
    """Aceita a URL completa (…#access_token=XYZ&…), 'access_token=XYZ' ou o token puro."""
    text = text.strip().strip('"').strip("'")
    if m := _TOKEN_RE.search(text):
        return m.group(1)
    if text.lower().startswith("oauth:"):
        text = text[6:]
    return text if _RAW_RE.match(text) else None


def find_browser() -> str | None:
    """Acha Chrome/Edge/Brave/Chromium instalado."""
    env = os.environ
    cands: list[str] = []
    if os.name == "nt":
        for base in (env.get("PROGRAMFILES"), env.get("PROGRAMFILES(X86)"), env.get("LOCALAPPDATA")):
            if not base:
                continue
            cands += [
                rf"{base}\Google\Chrome\Application\chrome.exe",
                rf"{base}\Microsoft\Edge\Application\msedge.exe",
                rf"{base}\BraveSoftware\Brave-Browser\Application\brave.exe",
                rf"{base}\Chromium\Application\chrome.exe",
            ]
    elif os.uname().sysname == "Darwin":  # type: ignore[attr-defined]
        cands += [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        ]
    for c in cands:
        if Path(c).exists():
            return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                 "microsoft-edge", "brave-browser"):
        if p := shutil.which(name):
            return p
    return None


async def browser_token(manifest: Manifest, timeout: float = 900) -> str | None:
    """Abre o navegador e espera o redirecionamento com o token. None se fechou/expirou.

    Levanta RuntimeError se não houver navegador ou zendriver (use o modo colar)."""
    try:
        import zendriver
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("zendriver não instalado") from e
    exe = find_browser()
    if not exe:
        raise RuntimeError("nenhum Chrome/Edge/Brave encontrado")
    browser = await zendriver.start(browser_executable_path=exe, sandbox=os.name != "posix" or os.geteuid() != 0)
    try:
        await browser.get(login_url(manifest))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not await browser.test_connection() or browser.main_tab is None:
                return None                     # usuário fechou a janela
            if m := _TOKEN_RE.search(str(browser.main_tab.url)):
                return m.group(1)
            await asyncio.sleep(0.5)
        return None
    finally:
        try:
            await browser.stop()
        except Exception:  # noqa: BLE001
            pass


async def validate(session: aiohttp.ClientSession, token: str) -> dict | None:
    """Retorna {'user_id','login','client_id',...} ou None se o token não vale mais."""
    async with session.get(VALIDATE_URL, headers={"Authorization": f"OAuth {token}"}) as r:
        if r.status != 200:
            return None
        return await r.json()
