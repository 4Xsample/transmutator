"""
Configuration module for Transmutator V2.

Loads configuration from config.yaml if present, falls back to defaults.
Supports reading and writing pipeline_selection and qbittorrent settings.
"""

import os
from tempfile import NamedTemporaryFile
from pathlib import Path
from typing import Dict, Any, Optional
from urllib.parse import urlparse

try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    yaml = None  # type: ignore[assignment]
    YAML_AVAILABLE = False

CONFIG_FILENAME = "config.yaml"
_PIPELINE_SELECTION_KEYS = ("importar", "convertir", "enviar")
_CATEGORIES_ORDER = ("lidarr", "tv-sonarr", "radarr")  # Música, Sèries, Pel·lícules
_DEFAULT_QBT_HOST = "http://localhost"
_DEFAULT_QBT_PORT = 8080
_DEFAULT_QBT_API_KEY_HEADER = "X-API-Key"
_DEFAULT_RADARR_URL = "http://localhost:7878"
_DEFAULT_SONARR_URL = "http://localhost:8989"
DEFAULT_AUDIO_PRIORITY = ["cat", "spa", "vo"]
_DEFAULT_TORRENT_BASE = "~/Videos/Torrent"
_DEFAULT_PLEX_DESTINATION = "~/Videos/Plex/Downloads"


def _parse_arr_connection(raw: Dict[str, Any], default_url: str, env_prefix: str) -> Dict[str, Any]:
    """Normalize Radarr / Sonarr connection settings with env fallback."""
    env_url = os.environ.get(f"{env_prefix}_URL", "").strip()
    env_key = os.environ.get(f"{env_prefix}_API_KEY", "").strip()

    raw_url = str(raw.get("url", "") or env_url).strip()
    raw_host = str(raw.get("host", "") or "").strip()
    raw_port = raw.get("port", None)

    if not raw_url and raw_host:
        if "://" not in raw_host:
            raw_host = f"http://{raw_host}"
        if raw_port not in (None, "", 0):
            raw_url = f"{raw_host.rstrip('/')}:{raw_port}"
        else:
            raw_url = raw_host

    if raw_url and "://" not in raw_url:
        raw_url = f"http://{raw_url}"

    url = (raw_url or default_url).rstrip("/")
    api_key = str(raw.get("api_key", "") or env_key).strip()
    enabled = bool(raw.get("enabled", bool(api_key and raw_url)))
    return {
        "enabled": enabled,
        "url": url,
        "api_key": api_key,
    }


def _parse_audio_priority(raw: Any) -> list[str]:
    """Normalize audio priority list (e.g. ['cat', 'spa', 'vo'])."""
    if not isinstance(raw, list) or not raw:
        return list(DEFAULT_AUDIO_PRIORITY)
    cleaned: list[str] = []
    for item in raw:
        code = str(item or "").strip().lower()
        if code and code not in cleaned:
            cleaned.append(code)
    return cleaned or list(DEFAULT_AUDIO_PRIORITY)


def _expand_path(path_str: str) -> Path:
    """Expand ~ and convert to Path."""
    return Path(os.path.expanduser(path_str))


def config_path() -> Path:
    """Resolve the installation config without depending on the working directory."""
    override = os.environ.get("TRANSMUTATOR_CONFIG")
    if override:
        path = Path(override).expanduser()
        if not path.is_absolute():
            raise ValueError("TRANSMUTATOR_CONFIG must be an absolute path")
        return path
    xdg_root = Path(os.environ.get("XDG_CONFIG_HOME", ""))
    if not xdg_root.is_absolute():
        xdg_root = Path.home() / ".config"
    return xdg_root / "transmutator" / CONFIG_FILENAME


def _parse_qbt_connection(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize qBittorrent connection settings with backward compatibility."""
    raw_url = str(raw.get("url", "") or "").strip()
    raw_host = str(raw.get("host", "") or "").strip()
    raw_port = raw.get("port", None)

    if raw_url and not raw_host:
        parsed = urlparse(raw_url if "://" in raw_url else f"http://{raw_url}")
        scheme = parsed.scheme or "http"
        hostname = parsed.hostname or "localhost"
        raw_host = f"{scheme}://{hostname}"
        if raw_port in (None, "", 0):
            raw_port = parsed.port or _DEFAULT_QBT_PORT

    host = raw_host or _DEFAULT_QBT_HOST
    try:
        port = int(raw_port or _DEFAULT_QBT_PORT)
    except (TypeError, ValueError):
        port = _DEFAULT_QBT_PORT

    return {
        "enabled": bool(raw.get("enabled", False)),
        "host": host,
        "port": port,
        "url": f"{host.rstrip('/')}:{port}",
        "username": str(raw.get("username", "") or "").strip(),
        "password": str(raw.get("password", "") or "").strip(),
        "api_key": str(raw.get("api_key", "") or "").strip(),
        "api_key_header": str(raw.get("api_key_header", "") or _DEFAULT_QBT_API_KEY_HEADER).strip() or _DEFAULT_QBT_API_KEY_HEADER,
        "processed_category": str(raw.get("processed_category", "") or "processat").strip() or "processat",
        "modify_torrent_category": bool(raw.get("modify_torrent_category", False)),
    }


def _load_config() -> Dict[str, Any]:
    """Load configuration from YAML file or return empty dict."""
    if not YAML_AVAILABLE or yaml is None:
        return {}
    p = config_path()
    if not p.exists():
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


class ConfigPersistenceError(RuntimeError):
    """The existing configuration could not be read or safely updated."""


def _read_config_for_update(path: Path) -> Dict[str, Any]:
    if not YAML_AVAILABLE or yaml is None:
        raise ConfigPersistenceError("YAML support is unavailable")
    try:
        with path.open(encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ConfigPersistenceError("Could not read the existing configuration") from exc
    if config is None:
        return {}
    if not isinstance(config, dict):
        raise ConfigPersistenceError("Existing configuration is not a mapping")
    return config


def _write_config(path: Path, config: Dict[str, Any]) -> None:
    if yaml is None:
        raise ConfigPersistenceError("YAML support is unavailable")
    # Replace only after the new YAML is complete; never truncate existing settings.
    tmp = None
    try:
        path = path.resolve()  # Preserve an existing symlink to the configuration.
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            yaml.safe_dump(config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    except (OSError, RuntimeError, UnicodeError, yaml.YAMLError) as exc:
        raise ConfigPersistenceError("Could not write the configuration") from exc
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass  # Do not mask the persistence error; the file is private.


_CONFIG = _load_config()


def _default_pipeline_selection() -> Dict[str, Dict[str, bool]]:
    """Default: all categories and phases enabled."""
    return {
        cat: {k: True for k in _PIPELINE_SELECTION_KEYS}
        for cat in _CATEGORIES_ORDER
    }


class Config:
    """Configuration class that loads from YAML with defaults."""
    
    # Paths - Load from YAML or use defaults
    _paths = _CONFIG.get("paths", {})
    TORRENT_BASE = _expand_path(_paths.get("torrent_base", _DEFAULT_TORRENT_BASE))
    TMP_STAGING = _expand_path(_paths.get("tmp_staging", "~/Videos/TMP"))
    OUTPUT_BASE = _expand_path(_paths.get("output_base", "~/Videos"))
    PLEX_DESTINATION = _expand_path(_paths.get("plex_destination", _DEFAULT_PLEX_DESTINATION))
    
    # Category mappings
    _categories = _CONFIG.get("categories", {})
    TORRENT_CATEGORIES = {
        "tv-sonarr": _categories.get("tv-sonarr", "tv-sonarr"),
        "radarr": _categories.get("radarr", "radarr"),
        "lidarr": _categories.get("lidarr", "lidarr"),
    }
    
    # qBittorrent API settings (updated at runtime by save_qbittorrent_config)
    _qbt = _parse_qbt_connection(_CONFIG.get("qbittorrent", {}))
    QBITTORRENT_ENABLED = _qbt["enabled"]
    QBITTORRENT_HOST = _qbt["host"]
    QBITTORRENT_PORT = _qbt["port"]
    QBITTORRENT_URL = _qbt["url"]
    QBITTORRENT_USERNAME = _qbt["username"]
    QBITTORRENT_PASSWORD = _qbt["password"]
    QBITTORRENT_API_KEY = _qbt["api_key"]
    QBITTORRENT_API_KEY_HEADER = _qbt["api_key_header"]
    PROCESSED_CATEGORY = _qbt["processed_category"]
    MODIFY_TORRENT_CATEGORY = _qbt["modify_torrent_category"]

    # Radarr & Sonarr API settings (VO lookup)
    _radarr = _parse_arr_connection(_CONFIG.get("radarr", {}), _DEFAULT_RADARR_URL, "RADARR")
    RADARR_ENABLED = _radarr["enabled"]
    RADARR_URL = _radarr["url"]
    RADARR_API_KEY = _radarr["api_key"]

    _sonarr = _parse_arr_connection(_CONFIG.get("sonarr", {}), _DEFAULT_SONARR_URL, "SONARR")
    SONARR_ENABLED = _sonarr["enabled"]
    SONARR_URL = _sonarr["url"]
    SONARR_API_KEY = _sonarr["api_key"]
    
    # Video settings
    VIDEO_EXTENSIONS = {".mkv", ".mp4", ".avi", ".mov", ".m4v", ".webm"}
    _video = _CONFIG.get("video", {})
    VIDEO_PRESET_MOVIES = _video.get("preset_movies", "4Xmovie")
    VIDEO_PRESET_SERIES = _video.get("preset_series", "4Xseries")
    VIDEO_TARGET_RESOLUTION = _video.get("target_resolution", "1080p")
    
    # Audio settings
    AUDIO_EXTENSIONS = {".mp3", ".flac", ".wav", ".ogg", ".aiff", ".m4a", ".aac"}
    AUDIO_LOSSY_EXTENSIONS = {".mp3", ".aac", ".ogg", ".m4a"}
    AUDIO_LOSSLESS_EXTENSIONS = {".flac", ".wav", ".aiff"}
    _audio = _CONFIG.get("audio", {})
    AUDIO_TARGET_BITRATE = _audio.get("target_bitrate", "320k")
    AUDIO_TARGET_FORMAT = _audio.get("target_format", "mp3")
    AUDIO_PRIORITY = _parse_audio_priority(_audio.get("priority", DEFAULT_AUDIO_PRIORITY))
    
    # HandBrake settings
    _tools = _CONFIG.get("tools", {})
    HANDBRAKE_CLI = _tools.get("handbrake_cli", "HandBrakeCLI")
    _presets_path = _tools.get("handbrake_presets_path", "~/.config/ghb/presets.json")
    HANDBRAKE_PRESETS_PATH = _expand_path(_presets_path)
    
    # FFmpeg / FFprobe settings
    FFMPEG_BIN = _tools.get("ffmpeg", "ffmpeg")
    FFPROBE_BIN = _tools.get("ffprobe", "ffprobe")
    
    @classmethod
    def get_torrent_path(cls, category: str) -> Path:
        """Get the torrent source path for a category."""
        mapped = cls.TORRENT_CATEGORIES.get(category, category)
        return cls.TORRENT_BASE / mapped
    
    @classmethod
    def get_tmp_path(cls, category: str) -> Path:
        """Get the temporary staging path for a category."""
        return cls.TMP_STAGING / category
    
    @classmethod
    def get_output_path(cls, category: str) -> Path:
        """Get the output path for processed files."""
        if category == "lidarr":
            return cls.OUTPUT_BASE.parent / "Music"
        elif category == "radarr":
            return cls.OUTPUT_BASE / "radarr"
        elif category == "tv-sonarr":
            return cls.OUTPUT_BASE / "sonarr"
        else:
            return cls.OUTPUT_BASE / category
    
    @classmethod
    def get_plex_path(cls, category: str) -> Path:
        """Get the final Plex destination path."""
        if category == "lidarr":
            return cls.PLEX_DESTINATION / "Music"
        else:
            return cls.PLEX_DESTINATION
    
    @classmethod
    def validate_paths(cls) -> Dict[str, bool]:
        """Validate that all configured paths exist or can be created."""
        results = {}
        
        # Check if base paths exist
        results["torrent_base"] = cls.TORRENT_BASE.exists()
        results["tmp_staging"] = cls.TMP_STAGING.exists() or cls.TMP_STAGING.parent.exists()
        results["plex_destination"] = cls.PLEX_DESTINATION.exists()
        
        # Check if tools are available
        import shutil
        results["handbrake_available"] = shutil.which(cls.HANDBRAKE_CLI) is not None
        results["ffmpeg_available"] = shutil.which(cls.FFMPEG_BIN) is not None
        
        return results


# ── Paths (for API / Web UI) ───────────────────────────────────────────


def get_paths_config() -> Dict[str, str]:
    """Return paths section for API (values as strings)."""
    return {
        "torrent_base": str(Config.TORRENT_BASE),
        "tmp_staging": str(Config.TMP_STAGING),
        "output_base": str(Config.OUTPUT_BASE),
        "plex_destination": str(Config.PLEX_DESTINATION),
    }


def save_paths_config(values: Dict[str, Any]) -> None:
    """Write paths to config.yaml (merge). Update Config in memory."""
    global _CONFIG
    path = config_path()
    config = _read_config_for_update(path)
    config.setdefault("paths", {})
    for key in ("torrent_base", "tmp_staging", "output_base", "plex_destination"):
        if key in values and values[key] is not None:
            config["paths"][key] = str(values[key]).strip()
    _write_config(path, config)
    _CONFIG = config
    _paths = config.get("paths", {})
    Config.TORRENT_BASE = _expand_path(_paths.get("torrent_base", _DEFAULT_TORRENT_BASE))
    Config.TMP_STAGING = _expand_path(_paths.get("tmp_staging", "~/Videos/TMP"))
    Config.OUTPUT_BASE = _expand_path(_paths.get("output_base", "~/Videos"))
    Config.PLEX_DESTINATION = _expand_path(_paths.get("plex_destination", _DEFAULT_PLEX_DESTINATION))


# ── Pipeline selection (pantalla inicial) ──────────────────────────────


def get_pipeline_selection() -> Dict[str, Dict[str, bool]]:
    """Return pipeline_selection from config: category -> { importar, convertir, enviar }."""
    raw = _CONFIG.get("pipeline_selection") or {}
    result = {}
    for cat in _CATEGORIES_ORDER:
        sub = raw.get(cat) or {}
        result[cat] = {
            k: bool(sub.get(k, True)) for k in _PIPELINE_SELECTION_KEYS
        }
    return result


def save_pipeline_selection(selection: Dict[str, Dict[str, bool]]) -> None:
    """Write pipeline_selection to config.yaml (merge with existing). Persist on every change."""
    global _CONFIG
    path = config_path()
    config = _read_config_for_update(path)
    config["pipeline_selection"] = {
        cat: {k: selection[cat][k] for k in _PIPELINE_SELECTION_KEYS}
        for cat in _CATEGORIES_ORDER
        if cat in selection
    }
    _write_config(path, config)
    _CONFIG = config


# ── qBittorrent i categories (popup configuració) ────────────────────────


def get_qbittorrent_config() -> Dict[str, Any]:
    """Return current qBittorrent and categories for the config UI."""
    qbt = _parse_qbt_connection(_CONFIG.get("qbittorrent") or {})
    cats = _CONFIG.get("categories") or {}
    return {
        "enabled": qbt["enabled"],
        "host": qbt["host"],
        "port": qbt["port"],
        "url": qbt["url"],
        "username": qbt["username"],
        "password": qbt["password"],
        "api_key": qbt["api_key"],
        "api_key_header": qbt["api_key_header"],
        "processed_category": qbt["processed_category"],
        "modify_torrent_category": qbt["modify_torrent_category"],
        "categories": {
            "lidarr": cats.get("lidarr", "lidarr"),
            "tv-sonarr": cats.get("tv-sonarr", "tv-sonarr"),
            "radarr": cats.get("radarr", "radarr"),
        },
    }


def save_qbittorrent_config(values: Dict[str, Any]) -> None:
    """Write qbittorrent and categories to config.yaml (merge). Update Config in memory."""
    global _CONFIG
    path = config_path()
    config = _read_config_for_update(path)
    config.setdefault("qbittorrent", {})
    host = str(values.get("host", "") or _DEFAULT_QBT_HOST).strip() or _DEFAULT_QBT_HOST
    try:
        port = int(values.get("port", "") or _DEFAULT_QBT_PORT)
    except (TypeError, ValueError):
        port = _DEFAULT_QBT_PORT
    config["qbittorrent"]["enabled"] = bool(values.get("enabled", False))
    config["qbittorrent"]["host"] = host
    config["qbittorrent"]["port"] = port
    config["qbittorrent"]["url"] = f"{host.rstrip('/')}:{port}"
    config["qbittorrent"]["username"] = str(values.get("username", "") or "").strip()
    config["qbittorrent"]["password"] = str(values.get("password", "") or "").strip()
    config["qbittorrent"]["api_key"] = str(values.get("api_key", "") or "").strip()
    config["qbittorrent"]["api_key_header"] = str(
        values.get("api_key_header", "") or _DEFAULT_QBT_API_KEY_HEADER
    ).strip() or _DEFAULT_QBT_API_KEY_HEADER
    config["qbittorrent"]["processed_category"] = str(
        values.get("processed_category", "") or "processat"
    ).strip() or "processat"
    config["qbittorrent"]["modify_torrent_category"] = bool(values.get("modify_torrent_category", False))
    config.setdefault("categories", {})
    for key in _CATEGORIES_ORDER:
        if key in values.get("categories", {}):
            config["categories"][key] = str(values["categories"][key] or key).strip() or key
    _write_config(path, config)
    _CONFIG = config
    # Update Config class so running app sees new values
    qbt = _parse_qbt_connection(config.get("qbittorrent", {}))
    Config.QBITTORRENT_ENABLED = qbt["enabled"]
    Config.QBITTORRENT_HOST = qbt["host"]
    Config.QBITTORRENT_PORT = qbt["port"]
    Config.QBITTORRENT_URL = qbt["url"]
    Config.QBITTORRENT_USERNAME = qbt["username"]
    Config.QBITTORRENT_PASSWORD = qbt["password"]
    Config.QBITTORRENT_API_KEY = qbt["api_key"]
    Config.QBITTORRENT_API_KEY_HEADER = qbt["api_key_header"]
    Config.PROCESSED_CATEGORY = qbt["processed_category"]
    Config.MODIFY_TORRENT_CATEGORY = qbt["modify_torrent_category"]
    Config.TORRENT_CATEGORIES = {
        k: config.get("categories", {}).get(k, k) for k in _CATEGORIES_ORDER
    }


# ── Radarr, Sonarr & Audio Priority (VO lookup) ──────────────────────────


def get_arr_config() -> Dict[str, Any]:
    """Return Radarr, Sonarr, and audio priority settings for the Web UI."""
    radarr = _parse_arr_connection(_CONFIG.get("radarr") or {}, _DEFAULT_RADARR_URL, "RADARR")
    sonarr = _parse_arr_connection(_CONFIG.get("sonarr") or {}, _DEFAULT_SONARR_URL, "SONARR")
    audio_raw = (_CONFIG.get("audio") or {}).get("priority", Config.AUDIO_PRIORITY)
    return {
        "radarr": radarr,
        "sonarr": sonarr,
        "audio_priority": _parse_audio_priority(audio_raw),
    }


def save_arr_config(values: Dict[str, Any]) -> None:
    """Write radarr, sonarr, and audio.priority to config.yaml (merge) and update Config."""
    global _CONFIG
    path = config_path()
    config = _read_config_for_update(path)

    if "radarr" in values and isinstance(values["radarr"], dict):
        parsed_r = _parse_arr_connection(values["radarr"], _DEFAULT_RADARR_URL, "RADARR")
        config["radarr"] = {
            "enabled": parsed_r["enabled"],
            "url": parsed_r["url"],
            "api_key": str(values["radarr"].get("api_key", "") or "").strip(),
        }

    if "sonarr" in values and isinstance(values["sonarr"], dict):
        parsed_s = _parse_arr_connection(values["sonarr"], _DEFAULT_SONARR_URL, "SONARR")
        config["sonarr"] = {
            "enabled": parsed_s["enabled"],
            "url": parsed_s["url"],
            "api_key": str(values["sonarr"].get("api_key", "") or "").strip(),
        }

    if "audio_priority" in values and values["audio_priority"] is not None:
        config.setdefault("audio", {})
        config["audio"]["priority"] = _parse_audio_priority(values["audio_priority"])

    _write_config(path, config)

    _CONFIG = config
    radarr_rt = _parse_arr_connection(config.get("radarr", {}), _DEFAULT_RADARR_URL, "RADARR")
    Config.RADARR_ENABLED = radarr_rt["enabled"]
    Config.RADARR_URL = radarr_rt["url"]
    Config.RADARR_API_KEY = radarr_rt["api_key"]

    sonarr_rt = _parse_arr_connection(config.get("sonarr", {}), _DEFAULT_SONARR_URL, "SONARR")
    Config.SONARR_ENABLED = sonarr_rt["enabled"]
    Config.SONARR_URL = sonarr_rt["url"]
    Config.SONARR_API_KEY = sonarr_rt["api_key"]

    Config.AUDIO_PRIORITY = _parse_audio_priority(
        (config.get("audio") or {}).get("priority", DEFAULT_AUDIO_PRIORITY)
    )
