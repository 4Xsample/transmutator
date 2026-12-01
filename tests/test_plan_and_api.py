"""Tests for pre-flight plan builder, audio_plan override in PipelineRunner, and Web API."""

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from src.audio_tracks import AudioTrackInfo, MediaProbeResult
from src.config import Config
from src.converter import ConversionResult, VideoConverter
from src.runtime_pipeline import PipelineRunner, build_execution_plan, media_plan_key
from src.web_server import ArrTestRequest, PlanRequest, api_arr_test, api_get_config, api_plan


class TestExecutionPlanAndRunner:
    def test_build_execution_plan_merges_tmp_and_torrent_and_resolves_vo(self, tmp_path, monkeypatch):
        tor_base = tmp_path / "torrent"
        tmp_base = tmp_path / "tmp"
        radarr_tor = tor_base / "radarr" / "Memories.of.Murder.2003"
        radarr_tor.mkdir(parents=True)
        movie_file = radarr_tor / "Memories.of.Murder.2003.mkv"
        movie_file.write_bytes(b"fake")

        monkeypatch.setattr(Config, "TORRENT_BASE", tor_base)
        monkeypatch.setattr(Config, "TMP_STAGING", tmp_base)
        monkeypatch.setattr(Config, "RADARR_ENABLED", True)
        monkeypatch.setattr(Config, "RADARR_API_KEY", "secret-key")
        monkeypatch.setattr(Config, "SONARR_ENABLED", False)

        monkeypatch.setattr(
            "src.runtime_pipeline.ArrServiceClient.ping",
            lambda self: {"version": "6.0.0"},
        )
        monkeypatch.setattr(
            "src.runtime_pipeline.ArrServiceClient.fetch_queue",
            lambda self, force_refresh=False: [],
        )
        monkeypatch.setattr(
            "src.runtime_pipeline.ArrServiceClient.parse_release",
            lambda self, release_title: {
                "title": "Memories of Murder",
                "year": 2003,
                "originalLanguage": {"id": 21, "name": "Korean"},
            },
        )
        monkeypatch.setattr(
            "src.runtime_pipeline.probe_media_file",
            lambda path: MediaProbeResult(
                width=1920,
                height=1080,
                video_codec="h264",
                audio_tracks=[
                    AudioTrackInfo(hb_index=1, stream_index=1, lang_code="eng", raw_lang="eng", title="Dub", codec="ac3", channels=6, is_dub=True),
                    AudioTrackInfo(hb_index=2, stream_index=2, lang_code="kor", raw_lang="kor", title="Original", codec="dts", channels=6),
                    AudioTrackInfo(hb_index=3, stream_index=3, lang_code="cat", raw_lang="cat", title="Català", codec="ac3", channels=6),
                ],
            ),
        )

        plan = build_execution_plan(
            selection={
                "radarr": {"importar": True, "convertir": True, "enviar": False},
                "tv-sonarr": {"importar": False, "convertir": False, "enviar": False},
                "lidarr": {"importar": False, "convertir": False, "enviar": False},
            }
        )

        assert plan["services"]["radarr"]["online"] is True
        assert len(plan["video_items"]) == 1
        item = plan["video_items"][0]
        assert item["id"] == "radarr:Memories.of.Murder.2003/Memories.of.Murder.2003.mkv"
        assert item["display_title"] == "Memories of Murder (2003)"
        assert item["vo_lang"] == "kor"
        assert item["selected_tracks"] == [3, 2]

    def test_runner_applies_audio_plan_and_respects_excluded_ids(self, tmp_path, monkeypatch):
        tmp_radarr = tmp_path / "radarr"
        tmp_radarr.mkdir(parents=True)
        keep_file = tmp_radarr / "keep.mkv"
        skip_file = tmp_radarr / "skip.mkv"
        keep_file.write_bytes(b"1")
        skip_file.write_bytes(b"2")

        monkeypatch.setattr(Config, "TMP_STAGING", tmp_path)
        monkeypatch.setattr(Config, "TORRENT_BASE", tmp_path / "nonexistent_torrent")
        monkeypatch.setattr(Config, "QBITTORRENT_ENABLED", False)

        recorded_calls = []

        def fake_convert(media, output_path=None, progress_callback=None, process_handle=None, audio_tracks=None):
            recorded_calls.append((media.path.name, audio_tracks))
            return ConversionResult(success=True, output_path=tmp_path / "out.mp4", duration_seconds=0.1, original_size=1, output_size=1)

        monkeypatch.setattr("src.runtime_pipeline.MediaConverter.convert", fake_convert)

        keep_key = media_plan_key("radarr", keep_file)
        skip_key = media_plan_key("radarr", skip_file)

        runner = PipelineRunner()
        monkeypatch.setattr(runner, "_reports_dir", lambda: tmp_path / "reports")

        started = runner.start(
            selection={
                "radarr": {"importar": False, "convertir": True, "enviar": False},
                "tv-sonarr": {"importar": False, "convertir": False, "enviar": False},
                "lidarr": {"importar": False, "convertir": False, "enviar": False},
            },
            audio_plan={keep_key: [3, 1, 2]},
            excluded_ids=[skip_key],
        )
        assert started is True

        deadline = time.time() + 2.0
        while time.time() < deadline:
            if runner.snapshot()["pipeline"] in {"completed", "error", "stopped"}:
                break
            time.sleep(0.01)

        assert runner.snapshot()["pipeline"] == "completed"
        assert recorded_calls == [("keep.mkv", [3, 1, 2])]
        # Excluded file must remain untouched in TMP
        assert skip_file.exists()


class TestWebServerPlanEndpoints:
    def test_config_and_plan_endpoints(self, monkeypatch):
        monkeypatch.setattr(
            "src.web_server.build_execution_plan",
            lambda selection=None: {
                "selection": selection or {},
                "audio_priority": ["cat", "spa", "vo"],
                "services": {
                    "radarr": {"enabled": False, "online": False, "count": 0, "error": ""},
                    "sonarr": {"enabled": False, "online": False, "count": 0, "error": ""},
                },
                "video_items": [],
                "music_summary": {"enabled": False, "total_tracks": 0, "lossless_to_convert": 0, "target_format": "MP3", "target_bitrate": "320k"},
                "transfer_summary": {"import_categories": [], "convert_categories": [], "send_categories": [], "import_only_files": 0, "send_ready_files": 0},
            },
        )
        body = api_get_config()
        assert "radarr" in body
        assert "sonarr" in body
        assert "audio_priority" in body

        plan_body = api_plan(PlanRequest())
        assert plan_body["audio_priority"] == ["cat", "spa", "vo"]

        monkeypatch.setattr(
            "src.arr_client.ArrServiceClient.test_connection",
            lambda self: {"success": True, "service": self.service, "url": self.url, "version": "5.14.0", "item_count": 42},
        )
        arr_res = api_arr_test(ArrTestRequest(service="radarr", url="http://localhost:7878", api_key="k"))
        assert arr_res["success"] is True
        assert arr_res["item_count"] == 42


@pytest.mark.skipif(
    shutil.which("HandBrakeCLI") is None or shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="Requires HandBrakeCLI, ffmpeg, and ffprobe",
)
def test_end_to_end_handbrake_audio_track_order_and_filtering(tmp_path, monkeypatch):
    """Verify VideoConverter.convert reorders and filters container audio streams in real MP4 output."""
    # Generate a fixture in the installed HandBrake's schema, without GUI presets.
    preset_name = "transmutator-test"
    preset_file = tmp_path / "presets.json"
    subprocess.run(
        ["HandBrakeCLI", "-Z", "Fast 1080p30", "--preset-export", preset_name,
         "--preset-export-file", str(preset_file)],
        check=True,
        capture_output=True,
    )
    monkeypatch.setattr(Config, "HANDBRAKE_PRESETS_PATH", preset_file)
    monkeypatch.setattr(Config, "VIDEO_PRESET_MOVIES", preset_name)
    src_mkv = tmp_path / "sample.mkv"
    out_mp4 = tmp_path / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f", "lavfi", "-i", "color=c=black:s=320x240:d=0.4",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=0.4",
            "-f", "lavfi", "-i", "sine=frequency=660:duration=0.4",
            "-f", "lavfi", "-i", "sine=frequency=880:duration=0.4",
            "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:a",
            "-c:v", "libx264", "-c:a", "ac3",
            "-metadata:s:a:0", "language=eng",
            "-metadata:s:a:1", "language=kor",
            "-metadata:s:a:2", "language=cat",
            str(src_mkv),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    result = VideoConverter.convert(
        src_mkv,
        out_mp4,
        category="radarr",
        audio_tracks=[3, 2],  # Català first, Korean VO second, drop English (#1)
    )
    assert result.success is True
    assert out_mp4.exists()

    probe_out = subprocess.check_output(
        ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", str(out_mp4)],
        text=True,
    )
    audio_streams = [s for s in json.loads(probe_out)["streams"] if s["codec_type"] == "audio"]
    langs = [s.get("tags", {}).get("language") for s in audio_streams]
    assert langs == ["cat", "kor"]
