from qllabel.settings import Settings


def test_old_high_resolution_setting_is_reset(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"high_resolution": true}')
    s = Settings.load(path)
    assert s.high_resolution is False
    assert s.settings_version == 2


def test_high_resolution_can_be_enabled_after_migration(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"high_resolution": true, "settings_version": 2}')
    s = Settings.load(path)
    assert s.high_resolution is True
