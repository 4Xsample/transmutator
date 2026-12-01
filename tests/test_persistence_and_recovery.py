"""Local error and retry regressions; no services or real config are used."""

import errno
from pathlib import Path
import shutil
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from qbittorrentapi import APIConnectionError, LoginFailed

from src import __version__, config, pipeline, qbittorrent, runtime_pipeline
from src.converter import ConversionResult, MediaConverter
from src.web_server import ConfigUpdate, api_put_config, app


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    monkeypatch.setattr(config, "config_path", lambda: path)
    monkeypatch.setattr(config, "_CONFIG", {"unrelated": True})
    return path


@pytest.mark.parametrize("body", [
    {"paths": {"output_base": "ignored"}},
    {"qbittorrent": {"enabled": True}},
    {"audio_priority": ["vo"]},
    {"pipeline_selection": {"radarr": {"importar": True, "convertir": False, "enviar": False}}},
])
def test_api_refuses_success_after_config_replace_failure(config_path, monkeypatch, body):
    original = b"unrelated: true\n"
    config_path.write_bytes(original)

    def fail_replace(self, target):
        raise OSError("private filesystem details")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(HTTPException) as error:
        api_put_config(ConfigUpdate(**body))
    assert error.value.status_code == 500
    assert error.value.detail == "Could not write the configuration"
    assert config_path.read_bytes() == original
    assert list(config_path.parent.iterdir()) == [config_path]
    assert config._CONFIG == {"unrelated": True}


def test_api_preserves_unreadable_yaml(config_path):
    config_path.write_bytes(b"not: [valid\n")
    with pytest.raises(HTTPException) as error:
        api_put_config(ConfigUpdate(pipeline_selection={}))
    assert error.value.status_code == 500
    assert config_path.read_bytes() == b"not: [valid\n"


def test_api_fails_without_yaml_support(config_path, monkeypatch):
    monkeypatch.setattr(config, "YAML_AVAILABLE", False)
    with pytest.raises(HTTPException) as error:
        api_put_config(ConfigUpdate(pipeline_selection={}))
    assert error.value.status_code == 500
    assert not config_path.exists()


def test_successful_api_save_merges_and_updates_runtime(config_path):
    config_path.write_text("unrelated: true\n")
    selection = {"radarr": {"importar": True, "convertir": True, "enviar": False}}
    assert api_put_config(ConfigUpdate(pipeline_selection=selection)) == {"status": "ok"}
    assert config.yaml.safe_load(config_path.read_text()) == {"unrelated": True, "pipeline_selection": selection}
    assert config.get_pipeline_selection()["radarr"] == selection["radarr"]
    assert app.openapi()["info"]["version"] == __version__


@pytest.mark.parametrize("screen_name", ["config_screen", "selection_screen"])
def test_tui_reports_config_write_error_without_crashing(monkeypatch, screen_name):
    from types import SimpleNamespace
    from src import config_screen, selection_screen

    failure = Mock(side_effect=config.ConfigPersistenceError("Could not write"))
    screen = Mock()
    if screen_name == "config_screen":
        monkeypatch.setattr(config_screen, "save_qbittorrent_config", failure)
        event = SimpleNamespace(button=SimpleNamespace(id="btn-config-save"))
        config_screen.ConfigScreen.on_button_pressed(screen, event)
        screen.dismiss.assert_not_called()
    else:
        monkeypatch.setattr(selection_screen, "save_pipeline_selection", failure)
        selection_screen.SelectionScreen._save_selection(screen)

    failure.assert_called_once()
    screen.notify.assert_called_once()
    assert screen.notify.call_args.kwargs["severity"] == "error"


@pytest.mark.parametrize(("failure", "kind"), [(LoginFailed, "auth"), (APIConnectionError, "network")])
def test_qbittorrent_configures_timeouts_and_distinguishes_failures(monkeypatch, failure, kind):
    service = Mock()
    service.app_version.side_effect = failure("private transport details")
    factory = Mock(return_value=service)
    monkeypatch.setattr(qbittorrent, "Client", factory)
    client = qbittorrent.QBittorrentClient(url="http://example.invalid")
    result = client.test_connection()
    assert factory.call_args.kwargs["REQUESTS_ARGS"] == {"timeout": (3.0, 10.0)}
    assert result["success"] is False and result["error_kind"] == kind
    assert "private transport details" not in result["error"]
    assert not client.connected


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.setattr(config.Config, "TORRENT_BASE", tmp_path / "torrent")
    monkeypatch.setattr(config.Config, "TMP_STAGING", tmp_path / "staging")
    monkeypatch.setattr(config.Config, "OUTPUT_BASE", tmp_path / "output")
    monkeypatch.setattr(config.Config, "PLEX_DESTINATION", tmp_path / "plex")
    monkeypatch.setattr(config.Config, "QBITTORRENT_ENABLED", True)
    monkeypatch.setattr(config.Config, "MODIFY_TORRENT_CATEGORY", True)
    client = Mock()
    client.connect.return_value = True
    client.mark_processed_media.return_value = {"success": True}
    factory = Mock(return_value=client)
    monkeypatch.setattr(runtime_pipeline, "QBittorrentClient", factory)

    def convert(media, **kwargs):
        output = MediaConverter._default_output_path(media)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(media.path.read_bytes())
        return ConversionResult(success=True, output_path=output)

    monkeypatch.setattr(MediaConverter, "convert", convert)
    runner = runtime_pipeline.PipelineRunner()
    monkeypatch.setattr(runner, "_reports_dir", lambda: tmp_path / "reports")
    return runner, factory


def _selection(convert=True, send=True):
    return {"radarr": {"importar": False, "convertir": convert, "enviar": send}}


@pytest.mark.parametrize("rsync", [False, True], ids=["shutil", "rsync"])
def test_partial_send_keeps_pending_and_send_only_retries(runner, monkeypatch, rsync):
    if rsync and not shutil.which("rsync"):
        pytest.skip("rsync not installed")
    monkeypatch.setattr(pipeline.LoadPhase, "_rsync_ok", staticmethod(lambda: rsync))
    instance, qbt_factory = runner
    stage = config.Config.get_tmp_path("radarr")
    stage.mkdir(parents=True)
    (stage / "a.mkv").write_bytes(b"delivered")
    (stage / "b.mkv").write_bytes(b"pending")
    plex = config.Config.PLEX_DESTINATION
    collision = plex / "b.mkv"
    collision.mkdir(parents=True)
    (collision / "blocker").touch()
    if not rsync:
        # Do not rely on the filesystem's directory enumeration order.
        original_rglob = Path.rglob
        monkeypatch.setattr(Path, "rglob", lambda self, pattern: iter(sorted(original_rglob(self, pattern))))

    instance._run_pipeline(_selection())
    snapshot = instance.snapshot()
    assert snapshot["pipeline"] == "error"
    assert {row["name"]: row["status"] for row in snapshot["files"]} == {"a.mkv": "done", "b.mkv": "pending"}
    output = config.Config.get_output_path("radarr")
    assert not (output / "a.mkv").exists()
    assert (output / "b.mkv").read_bytes() == b"pending"
    assert (plex / "a.mkv").read_bytes() == b"delivered"
    qbt_factory.assert_not_called()

    (collision / "blocker").unlink()
    collision.rmdir()
    instance._reset_runtime()
    instance._run_pipeline(_selection(convert=False))
    assert instance.snapshot()["pipeline"] == "completed"
    assert (plex / "b.mkv").read_bytes() == b"pending"
    assert not (output / "b.mkv").exists()
    qbt_factory.assert_not_called()  # No conversion-to-torrent provenance on a send-only retry.


@pytest.mark.parametrize(("send", "mount", "excluded", "state", "marked"), [
    (False, True, False, "completed", False),
    (True, False, False, "error", False),
    (True, True, True, "completed", False),
    (True, True, False, "completed", True),
])
def test_marks_only_delivered_batches(runner, monkeypatch, send, mount, excluded, state, marked):
    monkeypatch.setattr(pipeline.LoadPhase, "_rsync_ok", staticmethod(lambda: False))
    instance, qbt_factory = runner
    stage = config.Config.get_tmp_path("radarr") / "batch"
    stage.mkdir(parents=True)
    (stage / "a.mkv").write_bytes(b"video")
    if excluded:
        (stage / "b.mkv").write_bytes(b"excluded")
        instance._excluded_ids.add("radarr:batch/b.mkv")
    plex = config.Config.PLEX_DESTINATION
    if mount:
        plex.mkdir()
    instance._run_pipeline(_selection(send=send))
    assert instance.snapshot()["pipeline"] == state
    assert (plex / "batch/a.mkv").exists() is (mount and send)
    assert (config.Config.get_output_path("radarr") / "batch/a.mkv").exists() is not (mount and send)
    if marked:
        qbt_factory.return_value.mark_processed_media.assert_called_once()
    else:
        qbt_factory.assert_not_called()


def test_cross_device_copy_failure_does_not_publish_partial_file(tmp_path, monkeypatch):
    output, plex = tmp_path / "output", tmp_path / "plex"
    output.mkdir()
    plex.mkdir()
    source = output / "movie.mkv"
    source.write_bytes(b"complete video")
    final = plex / source.name
    final.write_bytes(b"previous video")
    replace = Path.replace
    copy2 = shutil.copy2

    def cross_device(self, target):
        if self == source:
            raise OSError(errno.EXDEV, "cross-device")
        return replace(self, target)

    def partial_copy(src, dst, **kwargs):
        dst.write_bytes(b"partial")
        raise OSError(errno.ENOSPC, "no space")

    monkeypatch.setattr(Path, "replace", cross_device)
    monkeypatch.setattr(shutil, "copy2", partial_copy)
    assert not pipeline.LoadPhase._shutil(output, plex, "radarr", None).success
    assert source.read_bytes() == b"complete video"
    assert final.read_bytes() == b"previous video"
    assert list(plex.iterdir()) == [final]

    monkeypatch.setattr(shutil, "copy2", copy2)
    assert pipeline.LoadPhase._shutil(output, plex, "radarr", None).success
    assert not source.exists()
    assert final.read_bytes() == b"complete video"