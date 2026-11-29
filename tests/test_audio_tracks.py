"""Tests for Radarr/Sonarr VO matching, ffprobe parsing, and audio track selection."""

from pathlib import Path

from src.arr_client import (
    ArrServiceClient,
    extract_arr_original_language,
    language_display_name,
    normalize_language_code,
    parse_media_query,
)
from src.audio_tracks import (
    build_handbrake_audio_args,
    parse_ffprobe_payload,
    select_audio_tracks,
)


class TestArrClientMatching:
    def test_normalize_and_display_languages(self):
        assert normalize_language_code("Korean") == "kor"
        assert normalize_language_code("ca") == "cat"
        assert normalize_language_code("es-ES") == "spa"
        assert language_display_name("kor") == "Coreà"
        assert language_display_name("cat") == "Català"

    def test_parse_media_query_movies_and_series(self):
        assert parse_media_query("Memories.of.Murder.2003.1080p.BluRay.REMUX.AVC.mkv") == (
            "memories of murder",
            2003,
        )
        assert parse_media_query("Dune - Part Two (2024) [2160p]") == ("dune part two", 2024)
        assert parse_media_query("Severance.S01E04.1080p.WEB-DL.mkv", is_series=True) == (
            "severance",
            None,
        )

    def test_match_media_resolves_vo_and_disambiguates_year(self):
        catalog = [
            {
                "title": "Oldboy",
                "originalTitle": "Oldeuboi",
                "year": 2003,
                "originalLanguage": {"id": 21, "name": "Korean"},
            },
            {
                "title": "Oldboy",
                "year": 2013,
                "originalLanguage": {"id": 1, "name": "English"},
            },
        ]
        client = ArrServiceClient("radarr", url="http://localhost:7878", api_key="dummy")
        match_2003 = client.match_media(
            Path("/mnt/Torrent/radarr/Oldboy.2003.1080p.REMUX/Oldboy.2003.mkv"),
            category_root=Path("/mnt/Torrent/radarr"),
            catalog=catalog,
        )
        assert match_2003 is not None
        assert match_2003["year"] == 2003
        assert match_2003["vo_lang"] == "kor"
        assert extract_arr_original_language(catalog[0]) == "kor"


class TestAudioTrackSelection:
    def test_korean_movie_keeps_cat_spa_vo_and_drops_english_dub_and_commentary(self):
        ffprobe_json = {
            "streams": [
                {"index": 0, "codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
                {"index": 1, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "eng", "title": "English Dub"}},
                {"index": 2, "codec_type": "audio", "codec_name": "dts", "profile": "DTS-HD MA", "channels": 6, "tags": {"language": "kor", "title": "Korean"}},
                {"index": 3, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "spa", "title": "Castellano"}},
                {"index": 4, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "cat", "title": "Català TV3"}},
                {"index": 5, "codec_type": "audio", "codec_name": "ac3", "channels": 2, "disposition": {"comment": 1}, "tags": {"language": "kor", "title": "Director Commentary"}},
            ]
        }
        probe = parse_ffprobe_payload(ffprobe_json)
        plan = select_audio_tracks(
            probe,
            category="radarr",
            arr_vo_lang="kor",
            arr_source="radarr",
            priority=["cat", "spa", "vo"],
        )
        # Expected order: Català (#4), Castellà (#3), Coreà VO (#2)
        assert plan.selected_indices == [4, 3, 2]
        assert plan.vo_lang == "kor"
        assert plan.warnings == []

    def test_korean_movie_missing_vo_drops_useless_english_dub_and_warns(self):
        ffprobe_json = {
            "streams": [
                {"index": 0, "codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
                {"index": 1, "codec_type": "audio", "codec_name": "dts", "channels": 6, "tags": {"language": "eng", "title": "English"}},
                {"index": 2, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "spa", "title": "Castellano"}},
                {"index": 3, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "cat", "title": "Català"}},
            ]
        }
        probe = parse_ffprobe_payload(ffprobe_json)
        plan = select_audio_tracks(
            probe,
            category="radarr",
            arr_vo_lang="kor",
            arr_source="radarr",
            priority=["cat", "spa", "vo"],
        )
        assert plan.selected_indices == [3, 2]
        assert any("Coreà" in w and "Anglès" in w for w in plan.warnings)

    def test_seven_audio_hollywood_remux_prefers_castellano_over_latino_and_rescues_und_catalan(self):
        ffprobe_json = {
            "streams": [
                {"index": 0, "codec_type": "video", "codec_name": "hevc", "width": 3840, "height": 2160},
                {"index": 1, "codec_type": "audio", "codec_name": "truehd", "profile": "Dolby TrueHD + Dolby Atmos", "channels": 8, "tags": {"language": "eng"}},
                {"index": 2, "codec_type": "audio", "codec_name": "eac3", "channels": 6, "tags": {"language": "fra"}},
                {"index": 3, "codec_type": "audio", "codec_name": "eac3", "channels": 6, "tags": {"language": "deu"}},
                {"index": 4, "codec_type": "audio", "codec_name": "eac3", "channels": 6, "tags": {"language": "ita"}},
                {"index": 5, "codec_type": "audio", "codec_name": "eac3", "channels": 6, "tags": {"language": "spa", "title": "Español Latino"}},
                {"index": 6, "codec_type": "audio", "codec_name": "eac3", "channels": 6, "tags": {"language": "spa", "title": "Castellano es-ES"}},
                {"index": 7, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "und", "title": "Català 3Cat"}},
            ]
        }
        probe = parse_ffprobe_payload(ffprobe_json)
        plan = select_audio_tracks(
            probe,
            category="radarr",
            arr_vo_lang="eng",
            arr_source="radarr",
            priority=["cat", "spa", "vo"],
        )
        assert plan.selected_indices == [7, 6, 1]
        assert plan.source_resolution == "2160p"
        assert plan.target_resolution == "1080p"

    def test_no_vo_guessing_when_arr_and_container_flags_absent(self):
        """Foreign tracks must NOT be guessed as VO without Radarr/Sonarr or explicit VO flag."""
        ffprobe_json = {
            "streams": [
                {"index": 0, "codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
                {"index": 1, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "fra", "title": "Français"}},
                {"index": 2, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "spa", "title": "Castellano"}},
                {"index": 3, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "cat", "title": "Català"}},
            ]
        }
        probe = parse_ffprobe_payload(ffprobe_json)
        plan = select_audio_tracks(probe, category="radarr", arr_vo_lang=None, priority=["cat", "spa", "vo"])
        assert plan.vo_lang is None
        assert plan.selected_indices == [3, 2]
        assert any("VO no identificada" in w for w in plan.warnings)

    def test_safety_fallback_never_leaves_zero_audio_tracks(self):
        ffprobe_json = {
            "streams": [
                {"index": 0, "codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
                {"index": 1, "codec_type": "audio", "codec_name": "ac3", "channels": 2, "tags": {"language": "und"}},
            ]
        }
        probe = parse_ffprobe_payload(ffprobe_json)
        plan = select_audio_tracks(probe, category="radarr", priority=["cat", "spa", "vo"])
        assert plan.selected_indices == [1]
        assert len(plan.warnings) >= 1

    def test_build_handbrake_audio_args_repeats_preset_params(self, tmp_path):
        presets_file = tmp_path / "presets.json"
        presets_file.write_text(
            """
            {
              "PresetList": [
                {
                  "PresetName": "4Xmovie",
                  "Folder": false,
                  "AudioList": [
                    {
                      "AudioEncoder": "av_aac",
                      "AudioBitrate": 160,
                      "AudioMixdown": "stereo",
                      "AudioTrackDRCSlider": 1.9,
                      "AudioTrackGainSlider": 3.8
                    }
                  ]
                }
              ]
            }
            """,
            encoding="utf-8",
        )
        args = build_handbrake_audio_args([4, 3, 2], preset_name="4Xmovie", presets_path=presets_file)
        assert args == [
            "--audio", "4,3,2",
            "--aencoder", "av_aac,av_aac,av_aac",
            "--ab", "160,160,160",
            "--mixdown", "stereo,stereo,stereo",
            "--drc", "1.9,1.9,1.9",
            "--gain", "3.8,3.8,3.8",
        ]
