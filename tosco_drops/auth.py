"""Login por código de dispositivo (OAuth device flow).

Você NUNCA digita usuário/senha aqui: o app mostra um código, você confirma em
twitch.tv/activate no seu navegador (com 2FA, se tiver). Só o token é guardado.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import aiohttp

from .gql import Manifest

DEVICE_URL = "https://id.twitch.tv/oauth2/device"
TOKEN_URL = "https://id.twitch.tv/oauth2/token"
VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"


@dataclass
class DeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    interval: int
    expires_at: float


def _headers(manifest: Manifest, device_id: str) -> dict[str, str]:
    c = manifest.client
    return {
        "Accept": "application/json",
        "Client-Id": c["client_id"],
        "Origin": c["client_url"],
        "Referer": c["client_url"],
        "User-Agent": c["user_agent"],
        "X-Device-Id": device_id,
    }


async def request_code(session: aiohttp.ClientSession, manifest: Manifest, device_id: str) -> DeviceCode:
    data = {"client_id": manifest.client["client_id"], "scopes": ""}
    async with session.post(DEVICE_URL, headers=_headers(manifest, device_id), data=data) as r:
        r.raise_for_status()
        j = await r.json()
    return DeviceCode(
        device_code=j["device_code"],
        user_code=j["user_code"],
        verification_uri=j["verification_uri"],
        interval=int(j.get("interval", 5)),
        expires_at=time.time() + int(j.get("expires_in", 1800)),
    )


async def poll_token(
    session: aiohttp.ClientSession, manifest: Manifest, device_id: str, code: DeviceCode
) -> dict | None:
    """Espera o usuário confirmar. Retorna dict do token, ou None se o código expirou."""
    data = {
        "client_id": manifest.client["client_id"],
        "device_code": code.device_code,
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
    }
    while time.time() < code.expires_at:
        await asyncio.sleep(code.interval)
        async with session.post(TOKEN_URL, headers=_headers(manifest, device_id), data=data) as r:
            if r.status == 200:
                return await r.json()
    return None


async def validate(session: aiohttp.ClientSession, token: str) -> dict | None:
    """Retorna {'user_id','login',...} ou None se o token não vale mais."""
    async with session.get(VALIDATE_URL, headers={"Authorization": f"OAuth {token}"}) as r:
        if r.status != 200:
            return None
        return await r.json()


async def refresh(
    session: aiohttp.ClientSession, manifest: Manifest, device_id: str, refresh_token: str
) -> dict | None:
    data = {
        "client_id": manifest.client["client_id"],
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with session.post(TOKEN_URL, headers=_headers(manifest, device_id), data=data) as r:
        return await r.json() if r.status == 200 else None
