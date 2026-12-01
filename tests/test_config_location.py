"""The active configuration is independent of the working directory."""

import stat

import pytest

from src import config, doctor


@pytest.mark.parametrize("xdg", [None, "relative/path", ""])
def test_defaults_to_home_config(monkeypatch, tmp_path, xdg):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("TRANSMUTATOR_CONFIG", raising=False)
    if xdg is None:
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    else:
        monkeypatch.setenv("XDG_CONFIG_HOME", xdg)
    assert config.config_path() == tmp_path / ".config/transmutator/config.yaml"


def test_override_has_priority_and_requires_absolute_path(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    override = tmp_path / "custom.yaml"
    monkeypatch.setenv("TRANSMUTATOR_CONFIG", str(override))
    assert config.config_path() == override
    monkeypatch.setenv("TRANSMUTATOR_CONFIG", "relative.yaml")
    with pytest.raises(ValueError, match="absolute path"):
        config.config_path()


def test_xdg_read_write_and_doctor_ignore_legacy_file(monkeypatch, tmp_path):
    monkeypatch.delenv("TRANSMUTATOR_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "_CONFIG", {})
    legacy = tmp_path / "config.yaml"
    legacy.write_text("legacy: true\n")
    assert config._load_config() == {}
    config.save_pipeline_selection({})
    active = tmp_path / "xdg/transmutator/config.yaml"
    assert config._load_config() == {"pipeline_selection": {}}
    assert legacy.read_text() == "legacy: true\n"
    assert stat.S_IMODE(active.stat().st_mode) == 0o600
    assert stat.S_IMODE(active.parent.stat().st_mode) == 0o700
    assert doctor.collect_diagnostics()["config_path"] == str(active)
    assert doctor.collect_diagnostics()["config_exists"] is True
