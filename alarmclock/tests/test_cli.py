from alarmclock import cli, storage


def _patch_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "APP_DIR", tmp_path)
    monkeypatch.setattr(storage, "ALARMS_FILE", tmp_path / "alarms.json")
    monkeypatch.setattr(storage, "CONFIG_FILE", tmp_path / "config.json")


def test_add_and_list(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["add", "09:00", "--label", "wake up", "--tz", "UTC"]) == 0
    capsys.readouterr()

    assert cli.main(["list"]) == 0
    out = capsys.readouterr().out
    assert "09:00" in out
    assert "wake up" in out
    assert "one-shot" in out


def test_add_uses_configured_default_tz(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    cli.main(["config", "set-tz", "Europe/London"])
    capsys.readouterr()
    cli.main(["add", "07:15"])
    alarms = storage.load_alarms()
    assert alarms[0].tz == "Europe/London"


def test_add_with_repeat(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["add", "09:00", "--repeat", "mon,tue", "--tz", "UTC"]) == 0
    alarms = storage.load_alarms()
    assert alarms[0].repeat == ["mon", "tue"]


def test_add_rejects_bad_time(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["add", "25:00"]) == 1
    assert storage.load_alarms() == []


def test_add_rejects_bad_repeat_day(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["add", "09:00", "--repeat", "funday"]) == 1
    assert storage.load_alarms() == []


def test_add_rejects_bad_timezone(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["add", "09:00", "--tz", "Not/AZone"]) == 1
    assert storage.load_alarms() == []


def test_remove_enable_disable(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    cli.main(["add", "09:00", "--tz", "UTC"])
    capsys.readouterr()

    assert cli.main(["disable", "1"]) == 0
    assert storage.load_alarms()[0].enabled is False

    assert cli.main(["enable", "1"]) == 0
    assert storage.load_alarms()[0].enabled is True

    assert cli.main(["remove", "1"]) == 0
    assert storage.load_alarms() == []

    assert cli.main(["remove", "99"]) == 1
    assert cli.main(["enable", "99"]) == 1


def test_config_set_and_show(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["config", "set-tz", "America/New_York"]) == 0
    capsys.readouterr()

    assert cli.main(["config", "show"]) == 0
    out = capsys.readouterr().out
    assert "America/New_York" in out


def test_config_set_tz_rejects_unknown_zone(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["config", "set-tz", "Nowhere/Fake"]) == 1


def test_timezones_search(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["timezones", "--search", "Kolkata"]) == 0
    out = capsys.readouterr().out
    assert "Asia/Kolkata" in out


def test_timezones_search_no_match(tmp_path, monkeypatch, capsys):
    _patch_paths(tmp_path, monkeypatch)
    assert cli.main(["timezones", "--search", "Nowhereland"]) == 0
    out = capsys.readouterr().out
    assert "No matching timezones." in out
