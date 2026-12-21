import json

from deskmat.server.auth import DeviceStore, PairingManager


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_pairing_code_is_single_use():
    pm = PairingManager()
    code = pm.start()
    assert len(code) == 6 and code.isdigit()
    assert pm.attempt(code) is True
    assert pm.attempt(code) is False
    assert not pm.is_open()


def test_pairing_code_expires():
    clock = FakeClock()
    pm = PairingManager(ttl=120, clock=clock)
    code = pm.start()
    clock.t += 121
    assert pm.attempt(code) is False


def test_pairing_closes_after_too_many_wrong_codes():
    pm = PairingManager(max_attempts=3)
    code = pm.start()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(3):
        assert pm.attempt(wrong) is False
    assert pm.attempt(code) is False  # window closed


def test_device_tokens_are_hashed_and_verified(tmp_path):
    store = DeviceStore(tmp_path / "devices.json")
    token = store.add("phone-12345678", "Realme 6i")
    raw = (tmp_path / "devices.json").read_text()
    assert token not in raw
    assert store.verify("phone-12345678", token)
    assert not store.verify("phone-12345678", token + "x")
    assert not store.verify("other-12345678", token)

    reloaded = DeviceStore(tmp_path / "devices.json")
    assert reloaded.verify("phone-12345678", token)
    assert reloaded.list()[0]["name"] == "Realme 6i"
    assert "tokenHash" not in reloaded.list()[0]


def test_remove_device(tmp_path):
    store = DeviceStore(tmp_path / "devices.json")
    token = store.add("phone-12345678", "A")
    assert store.remove("phone-12345678")
    assert not store.verify("phone-12345678", token)
    assert json.loads((tmp_path / "devices.json").read_text()) == {"devices": []}
