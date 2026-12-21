"""Cliente GQL da Twitch + manifesto de operações atualizável (a "autocorreção").

A Twitch troca os hashes das consultas persistidas de tempos em tempos. Em vez de
exigir um novo release a cada troca, os hashes vivem em um JSON de DADOS
(operations.json) que pode ser atualizado sozinho. Código nunca é baixado/executado.
"""
from __future__ import annotations

import asyncio
import copy
import json
import re
import secrets
import time
from pathlib import Path
from typing import Any

import aiohttp

from .config import atomic_write

BUNDLED = Path(__file__).parent / "data" / "operations.json"
GQL_URL = "https://gql.twitch.tv/gql"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class GQLError(Exception):
    pass


class AuthError(GQLError):
    """Token inválido/expirado: precisa logar de novo."""


class StaleOperation(GQLError):
    """Hash de consulta persistida rejeitado: manifesto desatualizado."""


class IntegrityError(GQLError):
    """Twitch pediu verificação de integridade (anti-bot)."""


def validate_manifest(d: Any) -> dict:
    if not isinstance(d, dict) or not isinstance(d.get("operations"), dict):
        raise ValueError("manifesto sem 'operations'")
    for key, op in d["operations"].items():
        if not isinstance(op, dict) or not isinstance(op.get("name"), str):
            raise ValueError(f"operação inválida: {key}")
        if not _HEX64.match(str(op.get("sha256", ""))):
            raise ValueError(f"hash inválido em {key}")
        if not isinstance(op.get("variables", {}), dict):
            raise ValueError(f"variables inválido em {key}")
    client = d.get("client", {})
    if client and not re.match(r"^[a-z0-9]{20,40}$", str(client.get("client_id", ""))):
        raise ValueError("client_id inválido")
    return d


def deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class Manifest:
    def __init__(self, data: dict, path: Path | None = None):
        self.data = validate_manifest(data)
        self.path = path

    @classmethod
    def load(cls, root: Path) -> "Manifest":
        """Usa a cópia do usuário se for válida e mais nova que a embutida."""
        bundled = json.loads(BUNDLED.read_text("utf8"))
        user = root / "operations.json"
        chosen = bundled
        if user.exists():
            try:
                u = validate_manifest(json.loads(user.read_text("utf8")))
                if u.get("updated", "") >= bundled.get("updated", ""):
                    chosen = u
            except (OSError, ValueError, json.JSONDecodeError):
                pass
        return cls(chosen, user)

    @property
    def updated(self) -> str:
        return str(self.data.get("updated", ""))

    @property
    def client(self) -> dict:
        return self.data["client"]

    def payload(self, key: str, variables: dict | None) -> dict:
        op = self.data["operations"].get(key)
        if op is None:
            raise GQLError(f"operação desconhecida: {key}")
        return {
            "operationName": op["name"],
            "extensions": {"persistedQuery": {"version": 1, "sha256Hash": op["sha256"]}},
            "variables": deep_merge(op.get("variables", {}), variables or {}),
        }

    async def refresh(self, session: aiohttp.ClientSession, url: str) -> bool:
        """Baixa manifesto remoto; só aceita se válido e não-mais-antigo. True se mudou."""
        if not url.startswith("https://"):
            return False
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as r:
            if r.status != 200:
                return False
            remote = validate_manifest(json.loads(await r.text()))
        if remote.get("updated", "") < self.updated or remote["operations"] == self.data["operations"]:
            return False
        self.data = remote
        if self.path:
            atomic_write(self.path, json.dumps(remote, indent=2))
        return True


class GQLClient:
    def __init__(self, session: aiohttp.ClientSession, manifest: Manifest, token: str, device_id: str):
        self.session = session
        self.manifest = manifest
        self.token = token
        self.device_id = device_id
        self.session_id = secrets.token_hex(8)
        self._lock = asyncio.Lock()
        self._last = 0.0

    def headers(self) -> dict[str, str]:
        c = self.manifest.client
        return {
            "Accept": "*/*",
            "Accept-Language": "en-US",
            "Authorization": f"OAuth {self.token}",
            "Client-Id": c["client_id"],
            "Client-Session-Id": self.session_id,
            "Origin": c["client_url"],
            "Referer": c["client_url"],
            "User-Agent": c["user_agent"],
            "X-Device-Id": self.device_id,
        }

    async def run(self, key: str, **variables: Any) -> dict:
        body = self.manifest.payload(key, variables)
        delay = 1.0
        for attempt in range(4):
            async with self._lock:  # no máximo ~6 req/s, gentil com a Twitch
                wait = 0.15 - (time.monotonic() - self._last)
                if wait > 0:
                    await asyncio.sleep(wait)
                self._last = time.monotonic()
            try:
                async with self.session.post(
                    GQL_URL, json=body, headers=self.headers(), timeout=aiohttp.ClientTimeout(total=30)
                ) as r:
                    if r.status == 401:
                        raise AuthError("token recusado (401)")
                    if r.status >= 500 or r.status == 429:
                        raise aiohttp.ClientError(f"HTTP {r.status}")
                    data = await r.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError):
                if attempt == 3:
                    raise
                await asyncio.sleep(delay)
                delay *= 2
                continue
            if isinstance(data, list):
                data = data[0]
            self._check(data)
            return data
        raise GQLError("falhou")  # inalcançável

    @staticmethod
    def _check(data: dict) -> None:
        for err in data.get("errors", []) or []:
            msg = str(err.get("message", ""))
            if "PersistedQueryNotFound" in msg:
                raise StaleOperation(msg)
            if "integrity" in msg.lower():
                raise IntegrityError(msg)
            if "unauthenticated" in msg.lower() or "invalid oauth" in msg.lower():
                raise AuthError(msg)
        if data.get("error") == "Unauthorized" or data.get("status") == 401:
            raise AuthError(str(data.get("message", "unauthorized")))
