import json
from datetime import datetime, timedelta, timezone

import pytest

from tosco_drops.config import Account, Settings
from tosco_drops.gql import GQLClient, IntegrityError, Manifest, StaleOperation, validate_manifest
from tosco_drops.models import campaign_from_json, in_mining_hours, rank_campaigns

NOW = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)


def camp(cid, game, end_days, minutes=60, current=0, linked=True, claimed=False, acl=None):
    iso = lambda d: (NOW + timedelta(days=d)).isoformat()
    j = {"id": cid, "name": cid, "game": {"id": "1", "displayName": game, "slug": game.lower()},
         "startAt": iso(-1), "endAt": iso(end_days), "self": {"isAccountConnected": linked},
         "timeBasedDrops": [{"id": cid + "d", "name": "d", "requiredMinutesWatched": minutes,
                             "benefitEdges": [{"benefit": {"name": "Skin", "imageAssetURL": "u"}}],
                             "self": {"currentMinutesWatched": current, "isClaimed": claimed}}]}
    if acl:
        j["allow"] = {"isEnabled": True, "channels": [{"id": "9", "name": c} for c in acl]}
    return campaign_from_json(j)


def test_parse_and_progress():
    c = camp("a", "Rust", 3, 60, 20)
    assert c.minutes_left(NOW) == 40 and c.eligible(NOW) and not c.acl


def test_acl_channels():
    c = camp("a", "Rust", 3, acl=["Streamer1"])
    assert c.acl and c.channels[0]["login"] == "streamer1"


def test_not_linked_or_claimed_not_eligible():
    assert not camp("a", "Rust", 3, linked=False).eligible(NOW)
    assert not camp("a", "Rust", 3, claimed=True).eligible(NOW)


def test_rank_priority_then_ending_soonest():
    s = Settings(priority=["Rust"])
    cs = [camp("x", "Other", 1), camp("r", "Rust", 9), camp("y", "Another", 5)]
    assert [c.id for c in rank_campaigns(cs, s, NOW)] == ["r", "x", "y"]


def test_rank_priority_only_and_exclude():
    cs = [camp("x", "Other", 1), camp("r", "Rust", 9), camp("b", "Bad", 2)]
    assert [c.id for c in rank_campaigns(cs, Settings(priority=["rust"], mode="priority_only"), NOW)] == ["r"]
    assert [c.id for c in rank_campaigns(cs, Settings(exclude=["bad"], mine_others=True), NOW)] == ["x", "r"]
    assert [c.id for c in rank_campaigns(cs, Settings(mine_others=False), NOW)] == []


def test_low_availability():
    cs = [camp("long", "A", 1, 600), camp("short", "B", 9, 30)]
    assert rank_campaigns(cs, Settings(mode="low_availability"), NOW)[0].id == "short"


def test_hours_window():
    s = Settings(hours_start=22, hours_end=6)
    assert in_mining_hours(s, datetime(2026, 1, 1, 23)) and in_mining_hours(s, datetime(2026, 1, 1, 3))
    assert not in_mining_hours(s, datetime(2026, 1, 1, 12))
    assert in_mining_hours(Settings(), datetime(2026, 1, 1, 12))


def test_bundled_manifest_valid_and_payload():
    from tosco_drops.gql import BUNDLED
    m = Manifest(json.loads(BUNDLED.read_text("utf8")))
    p = m.payload("GameDirectory", {"slug": "rust"})
    assert p["variables"]["slug"] == "rust" and p["variables"]["limit"] == 30
    assert p["extensions"]["persistedQuery"]["sha256Hash"] == m.data["operations"]["GameDirectory"]["sha256"]


def test_manifest_rejects_bad_data():
    for bad in ({}, {"operations": {"A": {"name": "A", "sha256": "xyz"}}},
                {"operations": {"A": {"name": "A", "sha256": "a" * 64}}, "client": {"client_id": "<script>"}}):
        with pytest.raises(ValueError):
            validate_manifest(bad)


def test_gql_error_mapping():
    with pytest.raises(StaleOperation):
        GQLClient._check({"errors": [{"message": "PersistedQueryNotFound"}]})
    with pytest.raises(IntegrityError):
        GQLClient._check({"errors": [{"message": "failed integrity check"}]})


def test_settings_roundtrip_and_type_guard(tmp_path):
    p = tmp_path / "s.json"
    s = Settings(priority=["A"])
    s.apply({"priority": ["B"], "port": "not-int", "evil": 1})
    assert s.priority == ["B"] and s.port == 8787
    s.save(p)
    assert Settings.load(p).priority == ["B"]


def test_account_store(tmp_path):
    a = Account(name="../x", access_token="t")
    a.save(tmp_path)
    assert Account.list_names(tmp_path) == ["x"]            # nome sanitizado, sem path traversal
    assert Account.load(tmp_path, "../x").access_token == "t"


def test_miner_ranked_respects_forced_channel_without_recursion(tmp_path):
    """Regressão: _ranked chamava a si mesmo (RecursionError) e parava a mineração."""
    import asyncio
    import aiohttp
    from tosco_drops.config import Account, Settings
    from tosco_drops.gql import Manifest
    from tosco_drops.miner import Miner

    async def go():
        async with aiohttp.ClientSession() as s:
            m = Miner(tmp_path, Account(name="t"), Settings(), Manifest.load(tmp_path), s, lambda *_: None, lambda *_: None)
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            assert m._ranked(now) == []          # sem campanhas, sem erro
            m.forced = ("canal", "Jogo")
            assert m._ranked(now) == []
    asyncio.run(go())


def test_heartbeat_heads_every_new_segment_once(tmp_path):
    """Regressão: HEAD só no último segmento fazia a Twitch parar de creditar minutos."""
    import asyncio
    from tosco_drops.miner import Miner

    class Resp:
        def __init__(self, status=200, body=""):
            self.status, self._body = status, body

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def text(self):
            return self._body

    class Session:
        def __init__(self):
            self.playlist, self.heads, self.bad = [], [], set()

        def get(self, url, **_):
            return Resp(body="#EXTM3U\n" + "\n".join(f"#EXTINF:2.0,\n{u}" for u in self.playlist))

        def head(self, url, **_):
            self.heads.append(url)
            return Resp(404 if url in self.bad else 200)

    async def go():
        s = Session()
        m = Miner(tmp_path, Account(name="t"), Settings(), Manifest.load(tmp_path), s, lambda *_: None, lambda *_: None)
        m._stream_urls["canal"] = "https://x/playlist"
        a, b, c, d = (f"https://x/{i}.ts" for i in range(4))
        s.playlist = [a, b, c]
        assert await m._heartbeat("canal") and s.heads == [a, b, c]
        s.heads, s.playlist, s.bad = [], [b, c, d], {d}
        assert not await m._heartbeat("canal") and s.heads == [d]     # repetidos não são reenviados
        s.heads, s.bad = [], set()
        assert await m._heartbeat("canal") and s.heads == [d]         # o que falhou é tentado de novo
        assert m._seen_chunks == {b, c, d}                            # não cresce sem limite
    asyncio.run(go())


def test_i18n_json_consistent():
    import json, re
    from pathlib import Path
    d = json.loads((Path(__file__).parent.parent / "tosco_drops" / "static" / "i18n.json").read_text("utf8"))["langs"]
    assert set(d) == {"en", "es", "ru", "zh-CN", "de", "fr", "tr", "ja"}
    keys = set(d["en"]["exact"])
    for lang, v in d.items():
        assert set(v["exact"]) == keys, lang
        assert all(t.strip() for t in v["exact"].values()), lang
        for rx, tpl in v["patterns"]:
            re.compile(rx)
            assert tpl.strip(), lang


def test_miner_restart_clears_transient_state_and_snapshot_has_pause_time(tmp_path):
    import asyncio, time
    import aiohttp
    from tosco_drops.config import Account, Settings
    from tosco_drops.gql import Manifest
    from tosco_drops.miner import Miner

    async def go():
        async with aiohttp.ClientSession() as s:
            m = Miner(tmp_path, Account(name="t"), Settings(), Manifest.load(tmp_path), s, lambda *_: None, lambda *_: None)
            m.forced = ("c", "J"); m._bad["x"] = time.time() + 900; m._nochan["y"] = time.time() + 300
            m.pause(30)
            assert m.snapshot()["paused_until"] > time.time()
            m.status = "mining"
            assert m.snapshot()["status"] == "paused"      # a pausa aparece na hora, sem esperar o ciclo
            await m.restart()
            try:
                assert m.forced is None and not m._bad and not m._nochan
                assert m.paused_until == 0.0 and m.snapshot()["paused_until"] == 0
                assert m._task is not None and not m._task.done() or m.status in ("starting", "login_required")
            finally:
                await m.stop()
    asyncio.run(go())


def test_watchdog_self_heals_stuck_progress_once(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from tosco_drops import health

    calls = []

    class FakeMiner:
        account = SimpleNamespace(login="u", access_token="t")
        status = "mining"
        paused_until = 0.0
        current = {"channel": "c", "drop": {"id": "d", "current": 5}}
        def say(self, *a, **k): pass
        async def restart(self): calls.append(1)

    async def go():
        monkeypatch.setattr(health, "STUCK_AFTER", 0)
        wd = health.Watchdog(SimpleNamespace(miners={"a": FakeMiner()}))
        async def ok(): return True
        wd._net_ok = ok
        await wd.check()                     # registra a assinatura
        f = await wd.check()                 # parado -> alerta + reinício automático
        await asyncio.sleep(0)
        assert "a:stuck" in f and len(calls) == 1
        await wd.check(); await asyncio.sleep(0)
        assert len(calls) == 1               # não reinicia em loop (limite de 30 min)
    asyncio.run(go())
