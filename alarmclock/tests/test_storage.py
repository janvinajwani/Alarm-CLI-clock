from alarmclock import storage
from alarmclock.models import Alarm


def _patch_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "APP_DIR", tmp_path)
    monkeypatch.setattr(storage, "ALARMS_FILE", tmp_path / "alarms.json")
    monkeypatch.setattr(storage, "CONFIG_FILE", tmp_path / "config.json")


def test_save_and_load_round_trip(tmp_path, monkeypatch):
    _patch_paths(tmp_path, monkeypatch)
    alarms = [
        Alarm(id=1, time="09:00", tz="Asia/Kolkata", label="wake up", repeat=["mon", "tue"]),
        Alarm(id=2, time="18:30", tz="UTC", enabled=False),
    ]
    storage.save_alarms(alarms)
    loaded = storage.load_alarms()

    assert len(loaded) == 2
    assert loaded[0].label == "wake up"
    assert loaded[0].repeat == ["mon", "tue"]
    assert loaded[1].enabled is False


def test_load_missing_file_returns_empty_list(tmp_path, monkeypatch):
    _patch_paths(tmp_path, monkeypatch)
    assert storage.load_alarms() == []


def test_atomic_write_leaves_no_temp_files_behind(tmp_path, monkeypatch):
    _patch_paths(tmp_path, monkeypatch)
    storage.save_alarms([Alarm(id=1, time="09:00", tz="UTC")])
    leftover = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
    assert leftover == []
    assert storage.ALARMS_FILE.exists()


def test_save_overwrites_cleanly(tmp_path, monkeypatch):
    _patch_paths(tmp_path, monkeypatch)
    storage.save_alarms([Alarm(id=1, time="09:00", tz="UTC")])
    storage.save_alarms([Alarm(id=1, time="10:00", tz="UTC")])
    loaded = storage.load_alarms()
    assert len(loaded) == 1
    assert loaded[0].time == "10:00"


def test_next_id_fills_gaps():
    alarms = [Alarm(id=1, time="09:00", tz="UTC"), Alarm(id=3, time="10:00", tz="UTC")]
    assert storage.next_id(alarms) == 2


def test_next_id_empty_list():
    assert storage.next_id([]) == 1


def test_config_default_when_missing(tmp_path, monkeypatch):
    _patch_paths(tmp_path, monkeypatch)
    config = storage.load_config()
    assert config["default_tz"] == "Asia/Kolkata"


def test_config_set_and_load(tmp_path, monkeypatch):
    _patch_paths(tmp_path, monkeypatch)
    storage.save_config({"default_tz": "America/New_York"})
    config = storage.load_config()
    assert config["default_tz"] == "America/New_York"
