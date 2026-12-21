"""Modelos e lógica pura de seleção (sem rede, fácil de testar)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .config import Settings


def parse_dt(s: str | None) -> datetime:
    if not s:
        return datetime.max.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Drop:
    id: str
    name: str
    required: int
    current: int = 0
    claimed: bool = False
    instance_id: str = ""
    start: datetime = field(default_factory=now_utc)
    end: datetime = field(default_factory=lambda: datetime.max.replace(tzinfo=timezone.utc))
    benefit: str = ""
    image: str = ""
    preconditions: list[str] = field(default_factory=list)

    @property
    def claimable(self) -> bool:
        return not self.claimed and bool(self.instance_id) and self.current >= self.required > 0

    def active(self, now: datetime) -> bool:
        return not self.claimed and self.start <= now < self.end

    def to_json(self) -> dict:
        return {"id": self.id, "name": self.name, "benefit": self.benefit, "image": self.image,
                "required": self.required, "current": self.current, "claimed": self.claimed}


@dataclass
class Campaign:
    id: str
    name: str
    game_id: str
    game: str
    slug: str
    start: datetime
    end: datetime
    linked: bool = True
    drops: list[Drop] = field(default_factory=list)
    channels: list[dict[str, str]] = field(default_factory=list)   # ACL: [{id, login}]
    acl: bool = False
    link: str = ""
    box_url: str = ""

    def pending(self, now: datetime) -> list[Drop]:
        done = {d.id for d in self.drops if d.claimed}
        return [d for d in self.drops if d.active(now) and all(p in done for p in d.preconditions)]

    def minutes_left(self, now: datetime) -> int:
        return sum(max(0, d.required - d.current) for d in self.pending(now))

    def eligible(self, now: datetime) -> bool:
        return self.linked and self.start <= now < self.end and bool(self.pending(now))

    def to_json(self, now: datetime) -> dict:
        total = sum(d.required for d in self.drops) or 1
        got = sum(min(d.current, d.required) if not d.claimed else d.required for d in self.drops)
        box = re.sub(r"-\d+x\d+(\.\w+)$", r"-285x380\1", self.box_url) if self.box_url else ""
        return {"id": self.id, "name": self.name, "game": self.game, "linked": self.linked,
                "box": box, "slug": self.slug, "link": self.link, "acl": [c["login"] for c in self.channels], "percent": round(got / total * 100),
                "end": self.end.isoformat() if self.end.year < 9999 else None,
                "minutes_left": self.minutes_left(now), "drops": [d.to_json() for d in self.drops]}


def campaign_from_json(c: dict[str, Any], progress: dict[str, dict] | None = None) -> Campaign:
    """Converte JSON da Twitch. `progress` = {drop_id: self-info} vindo do Inventory."""
    game = c.get("game") or {}
    camp = Campaign(
        id=c["id"], name=c.get("name", ""),
        game_id=str(game.get("id", "")), game=game.get("displayName") or game.get("name", ""),
        slug=game.get("slug", ""),
        start=parse_dt(c.get("startAt")), end=parse_dt(c.get("endAt")),
        linked=bool((c.get("self") or {}).get("isAccountConnected", True)),
        link=c.get("accountLinkURL") or c.get("accountLink") or "",
        box_url=((c.get("game") or {}).get("boxArtURL") or c.get("imageURL") or ""),
    )
    allow = c.get("allow") or {}
    if allow.get("isEnabled", True) and allow.get("channels"):
        camp.acl = True
        camp.channels = [{"id": str(ch["id"]), "login": ch.get("name", "").lower()}
                         for ch in allow["channels"] if ch.get("name")]
    for d in c.get("timeBasedDrops") or []:
        me = (progress or {}).get(d["id"]) or d.get("self") or {}
        edges = d.get("benefitEdges") or []
        ben = (edges[0].get("benefit") if edges else None) or {}
        camp.drops.append(Drop(
            id=d["id"], name=d.get("name", ""), required=int(d.get("requiredMinutesWatched", 0)),
            current=int(me.get("currentMinutesWatched", 0)), claimed=bool(me.get("isClaimed", False)),
            instance_id=me.get("dropInstanceID") or "",
            start=parse_dt(d.get("startAt")) if d.get("startAt") else camp.start,
            end=parse_dt(d.get("endAt")) if d.get("endAt") else camp.end,
            benefit=ben.get("name", ""), image=ben.get("imageAssetURL", ""),
            preconditions=[p["id"] for p in d.get("preconditionDrops") or []],
        ))
    return camp


def in_mining_hours(s: Settings, now_local: datetime) -> bool:
    if s.hours_start < 0 or s.hours_end < 0 or s.hours_start == s.hours_end:
        return True
    h = now_local.hour
    if s.hours_start < s.hours_end:
        return s.hours_start <= h < s.hours_end
    return h >= s.hours_start or h < s.hours_end  # atravessa a meia-noite


def rank_campaigns(campaigns: list[Campaign], s: Settings, now: datetime) -> list[Campaign]:
    """Ordena campanhas elegíveis conforme prioridade/modo. Primeira = a minerar."""
    prio = [g.casefold() for g in s.priority]
    excl = {g.casefold() for g in s.exclude}
    out: list[tuple[tuple, Campaign]] = []
    for c in campaigns:
        if not c.eligible(now) or c.game.casefold() in excl:
            continue
        g = c.game.casefold()
        if g in prio:
            rank = prio.index(g)
        elif s.mine_others and s.mode != "priority_only":
            rank = len(prio)
        else:
            continue
        if s.mode == "low_availability":
            tie = (c.minutes_left(now),)
        else:
            tie = (c.end,)
        out.append(((rank, *tie), c))
    out.sort(key=lambda t: t[0])
    return [c for _, c in out]
