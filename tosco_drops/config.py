"""Configuração, pasta de dados e armazenamento de contas."""
from __future__ import annotations

import json
import os
import secrets
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any


def data_dir() -> Path:
    env = os.environ.get("TOSCO_DATA")
    if env:
        p = Path(env)
    elif os.name == "nt":
        p = Path(os.environ.get("APPDATA", str(Path.home()))) / "ToscoDropsMine"
    else:
        base = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
        p = Path(base) / "tosco-drops-mine"
    p.mkdir(parents=True, exist_ok=True)
    return p


def atomic_write(path: Path, text: str, secret: bool = False) -> None:
    """Escrita atômica: nunca deixa arquivo pela metade se o app cair."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf8") as f:
            f.write(text)
        if secret:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


@dataclass
class Settings:
    # --- jogos ---
    priority: list[str] = field(default_factory=list)      # ordem de prioridade
    exclude: list[str] = field(default_factory=list)       # nunca minerar
    mine_others: bool = True                               # minerar jogos fora da lista (fallback)
    mode: str = "ending_soonest"                           # priority_only | ending_soonest | low_availability
    # --- canais ---
    favorite_channels: list[str] = field(default_factory=list)
    blocked_channels: list[str] = field(default_factory=list)
    only_favorites: bool = False
    # --- agenda ---
    hours_start: int = -1                                  # -1 = 24h; senão hora local 0-23
    hours_end: int = -1
    # --- notificações ---
    discord_webhook: str = ""
    ntfy_topic: str = ""
    telegram_token: str = ""
    telegram_chat: str = ""
    # --- web ---
    host: str = "127.0.0.1"
    port: int = 8787
    password: str = ""                                     # obrigatório se host != 127.0.0.1
    # --- atualização ---
    manifest_url: str = (
        "https://raw.githubusercontent.com/otosco/tosco-twitch-drops-mine/main/"
        "tosco_drops/data/operations.json"
    )
    release_repo: str = "otosco/tosco-twitch-drops-mine"
    auto_update_manifest: bool = True
    check_releases: bool = True

    @classmethod
    def load(cls, path: Path) -> "Settings":
        s = cls()
        if path.exists():
            try:
                raw = json.loads(path.read_text("utf8"))
                names = {f.name for f in fields(cls)}
                for k, v in raw.items():
                    if k in names and type(v) is type(getattr(s, k)):
                        setattr(s, k, v)
            except (OSError, json.JSONDecodeError):
                pass
        return s

    def save(self, path: Path) -> None:
        atomic_write(path, json.dumps(asdict(self), indent=2, ensure_ascii=False))

    def apply(self, patch: dict[str, Any]) -> None:
        """Aplica patch vindo da UI, validando tipos."""
        for f in fields(self):
            if f.name in patch and type(patch[f.name]) is type(getattr(self, f.name)):
                setattr(self, f.name, patch[f.name])


@dataclass
class Account:
    name: str
    access_token: str = ""
    refresh_token: str = ""
    user_id: str = ""
    login: str = ""
    device_id: str = field(default_factory=lambda: secrets.token_hex(16))

    @staticmethod
    def path(root: Path, name: str) -> Path:
        safe = "".join(c for c in name if c.isalnum() or c in "-_") or "default"
        return root / "accounts" / f"{safe}.json"

    @classmethod
    def load(cls, root: Path, name: str) -> "Account":
        p = cls.path(root, name)
        if p.exists():
            try:
                raw = json.loads(p.read_text("utf8"))
                names = {f.name for f in fields(cls)}
                return cls(**{k: v for k, v in raw.items() if k in names})
            except (OSError, json.JSONDecodeError, TypeError):
                pass
        return cls(name=name)

    def save(self, root: Path) -> None:
        atomic_write(self.path(root, self.name), json.dumps(asdict(self), indent=2), secret=True)

    @staticmethod
    def list_names(root: Path) -> list[str]:
        d = root / "accounts"
        return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []
