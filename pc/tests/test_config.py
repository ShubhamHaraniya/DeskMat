import json
import os
import time

import pytest

from deskmat.core.config_store import ConfigError, ConfigStore, validate
from deskmat.core.defaults import default_config


def test_default_config_is_valid():
    assert validate(default_config()) == []


def test_first_load_writes_defaults(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    cfg = store.load()
    assert (tmp_path / "config.json").exists()
    assert cfg["activeProfile"] == "default"
    assert store.find_tile("play")["action"] == {"type": "media", "op": "play_pause"}


def test_duplicate_tile_ids_rejected():
    cfg = default_config()
    cfg["profiles"][0]["pages"][1]["tiles"][0]["id"] = "play"
    assert any("used twice" in e for e in validate(cfg))


def test_tile_outside_grid_rejected():
    cfg = default_config()
    cfg["profiles"][0]["pages"][0]["tiles"][0]["col"] = 9
    assert any("does not fit" in e for e in validate(cfg))


def test_save_bumps_revision(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    cfg = store.load()
    assert store.save(cfg)["revision"] == cfg["revision"] + 1


def test_save_rejects_invalid(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    cfg = store.load()
    cfg["activeProfile"] = "nope"
    with pytest.raises(ConfigError):
        store.save(cfg)


def test_hand_edit_is_picked_up_and_bad_edit_ignored(tmp_path):
    path = tmp_path / "config.json"
    store = ConfigStore(path)
    cfg = store.load()
    rev = cfg["revision"]

    cfg["profiles"][0]["pages"][0]["tiles"][0]["label"] = "Back"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    future = time.time() + 5
    os.utime(path, (future, future))  # make sure mtime changes even on coarse filesystems
    assert store.reload_if_changed() is True
    assert store.find_tile("prev")["label"] == "Back"
    assert store.revision == rev + 1

    path.write_text("{ not json", encoding="utf-8")
    os.utime(path, (future + 5, future + 5))
    assert store.reload_if_changed() is False
    assert store.find_tile("prev")["label"] == "Back"  # kept the last good config


def test_missing_sections_filled_in(tmp_path):
    cfg = default_config()
    del cfg["server"]
    del cfg["deck"]
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    loaded = ConfigStore(tmp_path / "config.json").load()
    assert loaded["server"]["port"] == 8765
    assert loaded["deck"]["haptics"] is True
