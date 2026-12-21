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
    assert s.priority == ["B"] and s.port == 8080
    s.save(p)
    assert Settings.load(p).priority == ["B"]


def test_account_store(tmp_path):
    a = Account(name="../x", access_token="t")
    a.save(tmp_path)
    assert Account.list_names(tmp_path) == ["x"]            # nome sanitizado, sem path traversal
    assert Account.load(tmp_path, "../x").access_token == "t"
