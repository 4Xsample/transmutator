"""
Audio track inspection, VO-aware track selection, and HandBrakeCLI override builder.

Core domain logic kept independent of TUI / Web UI (4Xlabs coding standard §5.3).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .arr_client import (
    LANGUAGE_NAMES_CA,
    language_display_name,
    normalize_language_code,
)
from .config import Config, DEFAULT_AUDIO_PRIORITY

_GENERIC_HANDLER_NAMES = {
    "soundhandler",
    "audiohandler",
    "gpac iso audio handler",
    "iso media file produced by google inc.",
    "core media audio",
    "stereo",
    "surround",
}

_COMMENTARY_RE = re.compile(
    r"\b(commentary|comentari|comentaris|audiocomentari|comentarios|audiodescripcio|"
    r"audiodescripcion|audio\s*description|descriptive|visually\s*impaired)\b",
    re.IGNORECASE,
)
_DUB_RE = re.compile(
    r"\b(dub|dubbed|doblat|doblatge|doblaje|english\s+dub)\b",
    re.IGNORECASE,
)
_VO_RE = re.compile(
    r"\b(v\.?o\.?s?\.?e?|original|versio\s+original|version\s+original|version\s+originale)\b",
    re.IGNORECASE,
)
_LATINO_RE = re.compile(
    r"\b(latino|latam|latinoamericano|es[-_]419|mexicano|neutro)\b",
    re.IGNORECASE,
)
_CASTELLANO_RE = re.compile(
    r"\b(castellano|castella|espana|españa|es[-_]es|spain|iberia)\b",
    re.IGNORECASE,
)

_TITLE_LANG_HINTS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(catala|català|catalan|valencia|valencià|tv3|3cat)\b", re.IGNORECASE), "cat"),
    (re.compile(r"\b(castellano|castella|castellà|espanol|español|spanish|latino|es[-_]es|es[-_]419)\b", re.IGNORECASE), "spa"),
    (re.compile(r"\b(english|angles|anglès|ingles|inglés)\b", re.IGNORECASE), "eng"),
    (re.compile(r"\b(korean|corea|coreà|coreano|hangul)\b", re.IGNORECASE), "kor"),
    (re.compile(r"\b(japanese|japones|japonès|japonés|nihongo)\b", re.IGNORECASE), "jpn"),
    (re.compile(r"\b(french|frances|francès|francés|francais|français|vff|vfq)\b", re.IGNORECASE), "fra"),
    (re.compile(r"\b(german|alemany|aleman|alemán|deutsch)\b", re.IGNORECASE), "deu"),
    (re.compile(r"\b(italian|italia|italià|italiano)\b", re.IGNORECASE), "ita"),
    (re.compile(r"\b(portuguese|portugues|portuguès|português|pt[-_]br|pt[-_]pt)\b", re.IGNORECASE), "por"),
    (re.compile(r"\b(chinese|mandarin|cantonese|xines|xinès|chino)\b", re.IGNORECASE), "zho"),
    (re.compile(r"\b(russian|rus|ruso)\b", re.IGNORECASE), "rus"),
    (re.compile(r"\b(danish|danes|danès)\b", re.IGNORECASE), "dan"),
    (re.compile(r"\b(swedish|suec|sueco)\b", re.IGNORECASE), "swe"),
    (re.compile(r"\b(norwegian|noruec|noruego)\b", re.IGNORECASE), "nor"),
    (re.compile(r"\b(finnish|fines|finès)\b", re.IGNORECASE), "fin"),
    (re.compile(r"\b(basque|euskera|euskara|basc|vasco)\b", re.IGNORECASE), "eus"),
    (re.compile(r"\b(galician|gallec|gallego|galego)\b", re.IGNORECASE), "glg"),
]

_CODEC_QUALITY_RANK: Dict[str, int] = {
    "truehd": 70,
    "flac": 65,
    "pcm_s24le": 64,
    "pcm_s16le": 62,
    "dts": 60,
    "eac3": 50,
    "ac3": 40,
    "opus": 35,
    "aac": 30,
    "vorbis": 25,
    "mp3": 20,
}


@dataclass
class AudioTrackInfo:
    """Metadata for a single container audio stream."""

    hb_index: int  # 1-based index passed to HandBrakeCLI --audio
    stream_index: int
    lang_code: str
    raw_lang: str
    title: str
    codec: str
    profile: str = ""
    channels: int = 2
    channel_layout: str = ""
    is_default: bool = False
    is_original_flag: bool = False
    is_dub: bool = False
    is_commentary: bool = False
    is_latino: bool = False
    is_castellano: bool = False

    def format_channels(self) -> str:
        if self.channels == 8:
            return "7.1"
        if self.channels == 6:
            return "5.1"
        if self.channels == 2:
            return "2.0"
        if self.channels == 1:
            return "1.0"
        if self.channels > 0:
            return f"{self.channels}ch"
        return ""

    def format_codec(self) -> str:
        base = (self.codec or "audio").upper()
        prof = (self.profile or "").strip()
        if base == "DTS" and prof and "HD" in prof.upper():
            base = prof.upper()
        elif base == "TRUEHD" and "ATMOS" in prof.upper():
            base = "TrueHD Atmos"
        ch = self.format_channels()
        return f"{base} {ch}".strip()

    def display_label(self, vo_lang: Optional[str] = None) -> str:
        if self.lang_code == "spa" and self.is_latino:
            base = "Espanyol Llatí"
        else:
            base = language_display_name(self.lang_code)
        if self.is_commentary:
            return f"{base} (Comentaris)"
        if self.is_dub and self.lang_code != "cat" and self.lang_code != "spa" and self.lang_code != vo_lang:
            return f"{base} (Doblatge)"
        return base

    def detail_label(self) -> str:
        parts = [self.format_codec()]
        if self.title:
            parts.append(self.title)
        return " · ".join(p for p in parts if p)

    def to_dict(self, vo_lang: Optional[str] = None) -> Dict[str, Any]:
        is_vo = bool(vo_lang and self.lang_code == vo_lang and not self.is_commentary and not self.is_dub)
        return {
            "hb_index": self.hb_index,
            "stream_index": self.stream_index,
            "lang_code": self.lang_code,
            "raw_lang": self.raw_lang,
            "name": self.display_label(vo_lang=vo_lang),
            "title": self.title,
            "codec": self.codec,
            "channels": self.channels,
            "detail": self.detail_label(),
            "is_vo": is_vo,
            "is_commentary": self.is_commentary,
            "is_dub": self.is_dub,
            "is_latino": self.is_latino,
        }


@dataclass
class MediaProbeResult:
    """Video + audio stream inspection result from ffprobe."""

    width: Optional[int] = None
    height: Optional[int] = None
    video_codec: str = ""
    audio_tracks: List[AudioTrackInfo] = field(default_factory=list)
    probe_error: Optional[str] = None


@dataclass
class AudioSelectionPlan:
    """Resolved audio track selection & ordering for a video file."""

    selected_indices: List[int]
    all_tracks: List[AudioTrackInfo]
    vo_lang: Optional[str] = None
    vo_source: Optional[str] = None  # 'radarr' | 'sonarr' | 'container' | 'heuristic' | None
    warnings: List[str] = field(default_factory=list)
    source_resolution: str = ""
    target_resolution: str = "1080p"

    def selected_tracks(self) -> List[AudioTrackInfo]:
        by_idx = {t.hb_index: t for t in self.all_tracks}
        return [by_idx[idx] for idx in self.selected_indices if idx in by_idx]


def _infer_lang_from_title(title: str) -> str:
    if not title:
        return "und"
    # Strip accents lightly via regex patterns that already cover accented/unaccented
    for pattern, code in _TITLE_LANG_HINTS:
        if pattern.search(title):
            return code
    return "und"


def parse_ffprobe_payload(payload: Dict[str, Any]) -> MediaProbeResult:
    """Parse JSON output of ffprobe -show_streams into MediaProbeResult."""
    streams = payload.get("streams") or []
    width: Optional[int] = None
    height: Optional[int] = None
    video_codec = ""
    audio_tracks: List[AudioTrackInfo] = []
    hb_idx = 0

    for stream in streams:
        if not isinstance(stream, dict):
            continue
        codec_type = stream.get("codec_type")
        disposition = stream.get("disposition") or {}

        if codec_type == "video" and not disposition.get("attached_pic"):
            if width is None and stream.get("width"):
                width = int(stream["width"])
                height = int(stream.get("height") or 0) or None
                video_codec = str(stream.get("codec_name") or "")
            continue

        if codec_type != "audio":
            continue

        hb_idx += 1
        tags = stream.get("tags") or {}
        # Case-insensitive tag lookup
        tags_low = {str(k).lower(): str(v) for k, v in tags.items() if v is not None}
        raw_lang = tags_low.get("language", "").strip()
        raw_title = tags_low.get("title", "").strip()
        if not raw_title:
            handler = tags_low.get("handler_name", "").strip()
            if handler and handler.lower() not in _GENERIC_HANDLER_NAMES:
                raw_title = handler

        lang_code = normalize_language_code(raw_lang)
        if lang_code == "und" and raw_title:
            lang_code = _infer_lang_from_title(raw_title)

        is_commentary = bool(
            disposition.get("comment")
            or disposition.get("visual_impaired")
            or disposition.get("descriptions")
            or (raw_title and _COMMENTARY_RE.search(raw_title))
        )
        is_dub = bool(disposition.get("dub") or (raw_title and _DUB_RE.search(raw_title)))
        is_original = bool(disposition.get("original") or (raw_title and _VO_RE.search(raw_title)))
        is_latino = bool(raw_title and _LATINO_RE.search(raw_title)) or raw_lang.lower() in {"es-419", "es-mx", "es-la"}
        is_castellano = bool(raw_title and _CASTELLANO_RE.search(raw_title)) or raw_lang.lower() in {"es-es"}

        audio_tracks.append(
            AudioTrackInfo(
                hb_index=hb_idx,
                stream_index=int(stream.get("index", hb_idx)),
                lang_code=lang_code,
                raw_lang=raw_lang or "und",
                title=raw_title,
                codec=str(stream.get("codec_name") or ""),
                profile=str(stream.get("profile") or ""),
                channels=int(stream.get("channels") or 2),
                channel_layout=str(stream.get("channel_layout") or ""),
                is_default=bool(disposition.get("default")),
                is_original_flag=is_original,
                is_dub=is_dub,
                is_commentary=is_commentary,
                is_latino=is_latino,
                is_castellano=is_castellano,
            )
        )

    return MediaProbeResult(
        width=width,
        height=height,
        video_codec=video_codec,
        audio_tracks=audio_tracks,
    )


def probe_media_file(file_path: Path, ffprobe_bin: Optional[str] = None) -> MediaProbeResult:
    """Inspect a media file using ffprobe."""
    binary = ffprobe_bin or getattr(Config, "FFPROBE_BIN", "ffprobe")
    if shutil.which(binary) is None:
        return MediaProbeResult(probe_error=f"ffprobe not found ('{binary}')")
    if not file_path.exists():
        return MediaProbeResult(probe_error=f"File not found: {file_path}")

    try:
        proc = subprocess.run(
            [
                binary,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_streams",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            err = (proc.stderr or "").strip()[:200] or f"ffprobe exit {proc.returncode}"
            return MediaProbeResult(probe_error=err)
        data = json.loads(proc.stdout)
        return parse_ffprobe_payload(data)
    except Exception as exc:
        return MediaProbeResult(probe_error=str(exc))


def format_resolution_label(width: Optional[int], height: Optional[int]) -> str:
    """Convert pixel dimensions into standard resolution badge (2160p, 1080p, 720p...)."""
    if not width and not height:
        return ""
    w = width or 0
    h = height or 0
    if w >= 3800 or h >= 2100:
        return "2160p"
    if w >= 2500 or h >= 1400:
        return "1440p"
    if w >= 1900 or h >= 1000:
        return "1080p"
    if w >= 1200 or h >= 700:
        return "720p"
    if h >= 540:
        return "576p"
    if h > 0:
        return f"{h}p"
    return ""


def _find_preset_dict(preset_name: str, presets_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    path = presets_path or Config.HANDBRAKE_PRESETS_PATH
    if not path or not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None

    def _walk(nodes: Sequence[Any]) -> Optional[Dict[str, Any]]:
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if node.get("PresetName") == preset_name and not node.get("Folder", False):
                return node
            children = node.get("ChildrenArray")
            if isinstance(children, list):
                found = _walk(children)
                if found is not None:
                    return found
        return None

    preset_list = raw.get("PresetList")
    if isinstance(preset_list, list):
        return _walk(preset_list)
    return None


def compute_target_resolution(
    source_width: Optional[int],
    source_height: Optional[int],
    category: str,
    presets_path: Optional[Path] = None,
) -> str:
    """Compute effective output resolution badge based on HandBrake preset limits."""
    preset_name = Config.VIDEO_PRESET_SERIES if category == "tv-sonarr" else Config.VIDEO_PRESET_MOVIES
    preset = _find_preset_dict(preset_name, presets_path=presets_path)
    max_w = 1280 if category == "tv-sonarr" else 1920
    max_h = 720 if category == "tv-sonarr" else 1080
    allow_upscale = False
    if preset:
        max_w = int(preset.get("PictureWidth") or max_w)
        max_h = int(preset.get("PictureHeight") or max_h)
        allow_upscale = bool(preset.get("PictureAllowUpscaling", False))

    if source_width and source_height and not allow_upscale:
        eff_w = min(source_width, max_w)
        eff_h = min(source_height, max_h)
        return format_resolution_label(eff_w, eff_h) or format_resolution_label(max_w, max_h)
    return format_resolution_label(max_w, max_h) or Config.VIDEO_TARGET_RESOLUTION


def get_preset_audio_params(
    preset_name: str,
    presets_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Read AudioList[0] encoding parameters from HandBrake preset JSON."""
    defaults = {
        "encoder": "av_aac",
        "bitrate": 160,
        "mixdown": "stereo",
        "drc": 1.9,
        "gain": 3.8,
    }
    preset = _find_preset_dict(preset_name, presets_path=presets_path)
    if not preset:
        return defaults
    audio_list = preset.get("AudioList")
    if not isinstance(audio_list, list) or not audio_list:
        return defaults
    first = audio_list[0]
    if not isinstance(first, dict):
        return defaults
    return {
        "encoder": str(first.get("AudioEncoder") or defaults["encoder"]),
        "bitrate": int(first.get("AudioBitrate") or defaults["bitrate"]),
        "mixdown": str(first.get("AudioMixdown") or defaults["mixdown"]),
        "drc": float(first.get("AudioTrackDRCSlider", defaults["drc"])),
        "gain": float(first.get("AudioTrackGainSlider", defaults["gain"])),
    }


def build_handbrake_audio_args(
    audio_tracks: Sequence[int],
    preset_name: str,
    presets_path: Optional[Path] = None,
) -> List[str]:
    """
    Build HandBrakeCLI arguments to select & order exact 1-based audio tracks
    while preserving the preset's audio encoding parameters.
    """
    valid = [int(idx) for idx in audio_tracks if int(idx) >= 1]
    if not valid:
        return []

    params = get_preset_audio_params(preset_name, presets_path=presets_path)
    n = len(valid)
    tracks_csv = ",".join(str(idx) for idx in valid)
    encoders_csv = ",".join([params["encoder"]] * n)
    bitrates_csv = ",".join([str(params["bitrate"])] * n)
    mixdowns_csv = ",".join([params["mixdown"]] * n)

    args = [
        "--audio",
        tracks_csv,
        "--aencoder",
        encoders_csv,
        "--ab",
        bitrates_csv,
        "--mixdown",
        mixdowns_csv,
    ]
    if params["drc"] and params["drc"] > 0:
        args.extend(["--drc", ",".join([f"{params['drc']:g}"] * n)])
    if params["gain"] and params["gain"] != 0:
        args.extend(["--gain", ",".join([f"{params['gain']:g}"] * n)])
    return args


def _rank_candidate_track(track: AudioTrackInfo, target_lang: str, vo_lang: Optional[str]) -> Tuple[int, int, int, int, int]:
    """Higher tuple wins when multiple tracks share the same language."""
    # 1. Non-commentary always beats commentary
    not_comm = 0 if track.is_commentary else 1

    # 2. Regional / VO preference
    variant_score = 0
    if target_lang == "spa":
        if track.is_castellano:
            variant_score = 2
        elif track.is_latino:
            variant_score = -2
    if vo_lang and target_lang == vo_lang:
        if track.is_original_flag:
            variant_score += 3
        if track.is_dub:
            variant_score -= 3

    # 3. Channels & source codec quality
    channels = track.channels or 0
    codec_rank = _CODEC_QUALITY_RANK.get(track.codec.lower(), 10)
    if "hd" in track.profile.lower() or "atmos" in track.profile.lower():
        codec_rank += 8

    # 4. Earlier stream order tie-breaker
    order_tie = -track.hb_index
    return (not_comm, variant_score, channels, codec_rank, order_tie)


def resolve_vo_language(
    tracks: Sequence[AudioTrackInfo],
    arr_vo_lang: Optional[str] = None,
    arr_source: Optional[str] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Determine Original Version (VO) language code and source.

    Cascade:
      1. Radarr / Sonarr originalLanguage
      2. Container 'original' disposition or 'VO' title tag
      3. Heuristic: single non-commentary foreign language outside {cat, spa, eng, und}
      4. Fallback: 'eng' if present and not marked as dub
    """
    if arr_vo_lang and arr_vo_lang != "und":
        return normalize_language_code(arr_vo_lang), (arr_source or "arr")

    for track in tracks:
        if track.is_original_flag and not track.is_commentary and track.lang_code != "und":
            return track.lang_code, "container"

    non_comm = [t for t in tracks if not t.is_commentary and t.lang_code != "und"]
    foreign_codes = []
    for t in non_comm:
        if t.lang_code not in {"cat", "spa", "eng", "und"} and not t.is_dub:
            if t.lang_code not in foreign_codes:
                foreign_codes.append(t.lang_code)
    if len(foreign_codes) == 1:
        return foreign_codes[0], "heuristic"

    for t in non_comm:
        if t.lang_code == "eng" and not t.is_dub:
            return "eng", "default"

    return None, None


def select_audio_tracks(
    probe: MediaProbeResult,
    category: str = "radarr",
    arr_vo_lang: Optional[str] = None,
    arr_source: Optional[str] = None,
    priority: Optional[Sequence[str]] = None,
) -> AudioSelectionPlan:
    """
    Select and order audio tracks according to priority (default: cat -> spa -> vo).
    """
    tracks = list(probe.audio_tracks)
    src_res = format_resolution_label(probe.width, probe.height)
    tgt_res = compute_target_resolution(probe.width, probe.height, category)
    warnings: List[str] = []

    if probe.probe_error:
        warnings.append(f"No s'han pogut llegir pistes amb ffprobe: {probe.probe_error}")
        return AudioSelectionPlan(
            selected_indices=[],
            all_tracks=[],
            warnings=warnings,
            source_resolution=src_res,
            target_resolution=tgt_res,
        )

    if not tracks:
        return AudioSelectionPlan(
            selected_indices=[],
            all_tracks=[],
            warnings=["L'arxiu no conté pistes d'àudio"],
            source_resolution=src_res,
            target_resolution=tgt_res,
        )

    vo_lang, vo_source = resolve_vo_language(tracks, arr_vo_lang=arr_vo_lang, arr_source=arr_source)
    prio = list(priority or getattr(Config, "AUDIO_PRIORITY", DEFAULT_AUDIO_PRIORITY))

    wanted_langs: List[str] = []
    for slot in prio:
        token = slot.strip().lower()
        if token == "vo":
            if vo_lang and vo_lang != "und" and vo_lang not in wanted_langs:
                wanted_langs.append(vo_lang)
        else:
            norm = normalize_language_code(token)
            if norm != "und" and norm not in wanted_langs:
                wanted_langs.append(norm)

    selected_indices: List[int] = []
    for lang in wanted_langs:
        candidates = [
            t
            for t in tracks
            if t.lang_code == lang and not t.is_commentary and t.hb_index not in selected_indices
        ]
        if not candidates:
            continue
        candidates.sort(key=lambda t: _rank_candidate_track(t, lang, vo_lang), reverse=True)
        selected_indices.append(candidates[0].hb_index)

    # Check if known VO was missing in container
    if vo_lang and vo_lang not in {"und"}:
        has_vo_in_file = any(t.lang_code == vo_lang and not t.is_commentary for t in tracks)
        if not has_vo_in_file:
            vo_label = language_display_name(vo_lang)
            has_discarded_eng = (
                vo_lang != "eng"
                and any(t.lang_code == "eng" and t.hb_index not in selected_indices for t in tracks)
            )
            if has_discarded_eng:
                warnings.append(f"VO ({vo_label}) no trobada a l'arxiu — doblatge Anglès descartat")
            else:
                warnings.append(f"VO ({vo_label}) no trobada a l'arxiu")

    # Safety net: never leave a video with 0 audio tracks when tracks exist
    if not selected_indices:
        non_comm = [t for t in tracks if not t.is_commentary]
        fallback = non_comm[0] if non_comm else tracks[0]
        selected_indices.append(fallback.hb_index)
        warnings.append(
            f"Cap pista coincideix amb la prioritat — es conserva #{fallback.hb_index} ({fallback.display_label(vo_lang)})"
        )

    return AudioSelectionPlan(
        selected_indices=selected_indices,
        all_tracks=tracks,
        vo_lang=vo_lang,
        vo_source=vo_source,
        warnings=warnings,
        source_resolution=src_res,
        target_resolution=tgt_res,
    )
