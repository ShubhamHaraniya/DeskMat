import sys
import pytest
from deskmat.actions import ActionRunner, registered_types
from deskmat.platform.dryrun import DryRunPlatform


def make():
    p = DryRunPlatform()
    return p, ActionRunner(p, workers=1)


def test_builtin_types_registered():
    assert {"open_url", "open_path", "launch", "media", "volume", "hotkey"} <= set(registered_types())


def test_media_and_volume():
    p, r = make()
    assert r.run_sync({"type": "media", "op": "next"}).ok
    assert r.run_sync({"type": "volume", "op": "set", "value": 40}).ok
    assert p.calls == [("media", "next"), ("volume", "set", 5, 40)]


def test_bad_actions_give_errors_not_exceptions():
    _, r = make()
    cases = [
        {"type": "nope"},
        {"type": "media", "op": "explode"},
        {"type": "volume", "op": "set"},
        {"type": "volume", "op": "up", "step": 0},
        {"type": "open_url", "url": "file:///C:/Windows"},
        {"type": "open_url", "url": "not a url"},
        {"type": "open_path", "path": "C:/definitely/not/here"},
        {"type": "hotkey", "keys": []},
        {"type": "launch", "path": "notepad.exe", "args": "oops"},
        "not even a dict",
    ]
    for a in cases:
        res = r.run_sync(a)
        assert not res.ok and res.error, a


def test_open_url_allows_custom_schemes():
    p, r = make()
    assert r.run_sync({"type": "open_url", "url": "ms-settings:sound"}).ok
    assert p.calls == [("open_target", "ms-settings:sound")]


@pytest.mark.skipif(sys.platform != "win32", reason="%VAR% paths are expanded only on Windows")
def test_launch_expands_env(monkeypatch):
    monkeypatch.setenv("DESKMAT_TEST_DIR", "C:/Tools")
    p, r = make()
    assert r.run_sync({"type": "launch", "path": "%DESKMAT_TEST_DIR%/app.exe", "args": ["-x"]}).ok
    assert p.calls[0][1] == "C:/Tools/app.exe"
