"""
Radarr & Sonarr v3 API client for Original Language (VO) resolution.

Read-only narrow adapter (4Xlabs coding standard §5.3 & §5.6):
queries /api/v3/system/status and /api/v3/movie or /api/v3/series
without mutating remote state or exposing API keys in error messages.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .config import Config

# Canonical ISO 639-2 code -> Catalan display name
LANGUAGE_NAMES_CA: Dict[str, str] = {
    "cat": "Català",
    "spa": "Castellà",
    "eng": "Anglès",
    "kor": "Coreà",
    "jpn": "Japonès",
    "fra": "Francès",
    "deu": "Alemany",
    "ita": "Italià",
    "por": "Portuguès",
    "zho": "Xinès",
    "rus": "Rus",
    "dan": "Danès",
    "swe": "Suec",
    "nor": "Noruec",
    "fin": "Finès",
    "nld": "Neerlandès",
    "pol": "Polonès",
    "ces": "Txec",
    "hun": "Hongarès",
    "ron": "Romanès",
    "tur": "Turc",
    "ara": "Àrab",
    "hin": "Hindi",
    "tha": "Tailandès",
    "vie": "Vietnamita",
    "ind": "Indonesi",
    "fas": "Persa",
    "heb": "Hebreu",
    "ell": "Grec",
    "ukr": "Ucraïnès",
    "isl": "Islandès",
    "eus": "Basc",
    "glg": "Gallec",
    "tgl": "Tagal",
    "msa": "Malai",
    "tam": "Tàmil",
    "tel": "Telugu",
    "ben": "Bengalí",
    "urd": "Urdú",
    "srp": "Serbi",
    "hrv": "Croat",
    "bul": "Búlgar",
    "slk": "Eslovac",
    "slv": "Eslovè",
    "lit": "Lituà",
    "lav": "Letó",
    "est": "Estonià",
    "cat_val": "Valencià",
    "und": "Desconegut",
}

# Aliases (ISO 639-1, ISO 639-2B/T, English names from Radarr/Sonarr, Catalan/Spanish labels) -> canonical ISO 639-2
LANGUAGE_ALIASES: Dict[str, str] = {
    # Catalan
    "ca": "cat",
    "cat": "cat",
    "catalan": "cat",
    "catala": "cat",
    "valencia": "cat",
    "valencian": "cat",
    # Spanish
    "es": "spa",
    "spa": "spa",
    "esp": "spa",
    "spanish": "spa",
    "castellano": "spa",
    "castella": "spa",
    "espanol": "spa",
    "castilian": "spa",
    # English
    "en": "eng",
    "eng": "eng",
    "english": "eng",
    "angles": "eng",
    "ingles": "eng",
    # Korean
    "ko": "kor",
    "kor": "kor",
    "korean": "kor",
    "corea": "kor",
    "coreano": "kor",
    # Japanese
    "ja": "jpn",
    "jpn": "jpn",
    "jap": "jpn",
    "japanese": "jpn",
    "japones": "jpn",
    # French
    "fr": "fra",
    "fra": "fra",
    "fre": "fra",
    "french": "fra",
    "frances": "fra",
    "francais": "fra",
    # German
    "de": "deu",
    "deu": "deu",
    "ger": "deu",
    "german": "deu",
    "alemany": "deu",
    "aleman": "deu",
    "deutsch": "deu",
    # Italian
    "it": "ita",
    "ita": "ita",
    "italian": "ita",
    "italia": "ita",
    "italiano": "ita",
    # Portuguese
    "pt": "por",
    "por": "por",
    "portuguese": "por",
    "portugues": "por",
    # Chinese / Cantonese / Mandarin
    "zh": "zho",
    "zho": "zho",
    "chi": "zho",
    "cmn": "zho",
    "yue": "zho",
    "chinese": "zho",
    "mandarin": "zho",
    "cantonese": "zho",
    "xines": "zho",
    "chino": "zho",
    # Russian
    "ru": "rus",
    "rus": "rus",
    "russian": "rus",
    "ruso": "rus",
    # Nordic
    "da": "dan",
    "dan": "dan",
    "danish": "dan",
    "sv": "swe",
    "swe": "swe",
    "swedish": "swe",
    "no": "nor",
    "nb": "nor",
    "nn": "nor",
    "nor": "nor",
    "nob": "nor",
    "nno": "nor",
    "norwegian": "nor",
    "fi": "fin",
    "fin": "fin",
    "finnish": "fin",
    "is": "isl",
    "isl": "isl",
    "ice": "isl",
    "icelandic": "isl",
    # Dutch / Central / Eastern Europe
    "nl": "nld",
    "nld": "nld",
    "dut": "nld",
    "dutch": "nld",
    "flemish": "nld",
    "pl": "pol",
    "pol": "pol",
    "polish": "pol",
    "cs": "ces",
    "ces": "ces",
    "cze": "ces",
    "czech": "ces",
    "hu": "hun",
    "hun": "hun",
    "hungarian": "hun",
    "ro": "ron",
    "ron": "ron",
    "rum": "ron",
    "romanian": "ron",
    "tr": "tur",
    "tur": "tur",
    "turkish": "tur",
    "uk": "ukr",
    "ukr": "ukr",
    "ukrainian": "ukr",
    "el": "ell",
    "ell": "ell",
    "gre": "ell",
    "greek": "ell",
    "sr": "srp",
    "srp": "srp",
    "serbian": "srp",
    "hr": "hrv",
    "hrv": "hrv",
    "croatian": "hrv",
    "bg": "bul",
    "bul": "bul",
    "bulgarian": "bul",
    "sk": "slk",
    "slk": "slk",
    "slo": "slk",
    "slovak": "slk",
    "sl": "slv",
    "slv": "slv",
    "slovenian": "slv",
    # Asian / Middle Eastern / Others
    "ar": "ara",
    "ara": "ara",
    "arabic": "ara",
    "hi": "hin",
    "hin": "hin",
    "hindi": "hin",
    "th": "tha",
    "tha": "tha",
    "thai": "tha",
    "vi": "vie",
    "vie": "vie",
    "vietnamese": "vie",
    "id": "ind",
    "ind": "ind",
    "indonesian": "ind",
    "fa": "fas",
    "fas": "fas",
    "per": "fas",
    "persian": "fas",
    "farsi": "fas",
    "he": "heb",
    "heb": "heb",
    "hebrew": "heb",
    "eu": "eus",
    "eus": "eus",
    "baq": "eus",
    "basque": "eus",
    "euskera": "eus",
    "gl": "glg",
    "glg": "glg",
    "galician": "glg",
    "galego": "glg",
    "tl": "tgl",
    "tgl": "tgl",
    "tagalog": "tgl",
    "ms": "msa",
    "msa": "msa",
    "may": "msa",
    "malay": "msa",
    "ta": "tam",
    "tam": "tam",
    "tamil": "tam",
    "te": "tel",
    "tel": "tel",
    "telugu": "tel",
    "bn": "ben",
    "ben": "ben",
    "bengali": "ben",
    "ur": "urd",
    "urd": "urd",
    "urdu": "urd",
    "und": "und",
    "unknown": "und",
}

_RELEASE_STOPWORDS = {
    "2160p",
    "1080p",
    "1080i",
    "720p",
    "576p",
    "480p",
    "4k",
    "uhd",
    "bluray",
    "bdrip",
    "brrip",
    "remux",
    "bdremux",
    "web",
    "webdl",
    "webrip",
    "hdtv",
    "dvdrip",
    "x264",
    "x265",
    "h264",
    "h265",
    "hevc",
    "avc",
    "xvid",
    "divx",
    "10bit",
    "8bit",
    "hdr",
    "hdr10",
    "dv",
    "dovi",
    "dolby",
    "vision",
    "atmos",
    "truehd",
    "dts",
    "dtshd",
    "eac3",
    "ac3",
    "aac",
    "flac",
    "ddp5",
    "dd5",
    "multi",
    "dual",
    "tri",
    "proper",
    "repack",
    "extended",
    "unrated",
    "remastered",
    "criterion",
    "sub",
    "subs",
    "vose",
}


def _strip_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def normalize_language_code(raw: Optional[str]) -> str:
    """Normalize an ISO code or language name to a canonical 3-letter code."""
    if not raw:
        return "und"
    cleaned = _strip_accents(str(raw).strip().lower())
    # Handle BCP-47 tags such as 'es-ES', 'zh-Hans', 'pt-BR'
    primary = re.split(r"[-_\s()]+", cleaned)[0]
    if cleaned in LANGUAGE_ALIASES:
        return LANGUAGE_ALIASES[cleaned]
    if primary in LANGUAGE_ALIASES:
        return LANGUAGE_ALIASES[primary]
    if len(primary) == 3 and primary.isalpha():
        return primary
    return "und"


def language_display_name(code: str) -> str:
    """Return Catalan display name for a canonical language code."""
    norm = normalize_language_code(code)
    if norm in LANGUAGE_NAMES_CA:
        return LANGUAGE_NAMES_CA[norm]
    return code.upper() if code else "Desconegut"


def clean_title_tokens(raw: str) -> str:
    """Normalize a title to lowercase alphanumeric space-separated tokens."""
    ascii_str = _strip_accents(raw.lower())
    ascii_str = ascii_str.replace("&", " and ")
    tokens = re.findall(r"[a-z0-9]+", ascii_str)
    return " ".join(tokens)


def parse_media_query(raw_name: str, is_series: bool = False) -> Tuple[str, Optional[int]]:
    """
    Extract clean title and optional year from a release folder or filename.

    Examples:
        'Memories.of.Murder.2003.1080p.BluRay.REMUX.mkv' -> ('memories of murder', 2003)
        'Dune - Part Two (2024) [1080p]' -> ('dune part two', 2024)
        'Severance.S01E02.1080p.WEB-DL.mkv' -> ('severance', None)
    """
    stem = raw_name
    if "." in stem and stem.lower().endswith((".mkv", ".mp4", ".avi", ".mov", ".m4v", ".webm")):
        stem = Path(stem).stem

    # Remove leading bracket tags like [Grupo] or www.site.com -
    stem = re.sub(r"^\[[^\]]+\]\s*", "", stem)

    # For series, cut at S01 / S01E02 / 1x02 / Season 1 / Temporada 1
    if is_series:
        m_ep = re.search(r"\b(s\d{1,2}(e\d{1,3})?|\d{1,2}x\d{2}|season\s*\d+|temporada\s*\d+)\b", stem, re.IGNORECASE)
        if m_ep and m_ep.start() > 1:
            stem = stem[: m_ep.start()]

    # Check parenthesized year e.g. Title (2003)
    paren_year: Optional[int] = None
    m_paren = re.search(r"[\(\[](19\d{2}|20\d{2})[\)\]]", stem)
    if m_paren:
        paren_year = int(m_paren.group(1))
        stem = stem[: m_paren.start()]

    # Tokenize
    raw_tokens = re.findall(r"[A-Za-zÀ-ÿ0-9']+", stem.replace("_", " ").replace(".", " "))
    kept: List[str] = []
    detected_year = paren_year

    for idx, tok in enumerate(raw_tokens):
        low = _strip_accents(tok.lower()).strip("'")
        if not low:
            continue
        if idx >= 1 and re.fullmatch(r"19\d{2}|20\d{2}", low) and detected_year is None:
            detected_year = int(low)
            break
        if idx >= 1 and low in _RELEASE_STOPWORDS:
            break
        kept.append(low)

    if not kept and raw_tokens:
        kept = [_strip_accents(t.lower()) for t in raw_tokens[:4]]

    return " ".join(kept).strip(), detected_year


def extract_arr_original_language(entry: Dict[str, Any]) -> Optional[str]:
    """Extract canonical 3-letter VO code from a Radarr movie or Sonarr series dict."""
    orig = entry.get("originalLanguage")
    if isinstance(orig, dict):
        name = orig.get("name") or orig.get("code") or ""
        code = normalize_language_code(str(name))
        if code != "und":
            return code
    elif isinstance(orig, str) and orig.strip():
        code = normalize_language_code(orig)
        if code != "und":
            return code
    return None


class ArrServiceClient:
    """Lightweight HTTP client for Radarr (/api/v3/movie) or Sonarr (/api/v3/series)."""

    def __init__(
        self,
        service: str,
        url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: float = 5.0,
    ) -> None:
        self.service = service.lower().strip()  # 'radarr' or 'sonarr'
        if self.service == "radarr":
            default_url = Config.RADARR_URL
            default_key = Config.RADARR_API_KEY
        else:
            default_url = Config.SONARR_URL
            default_key = Config.SONARR_API_KEY

        self.url = (url if url is not None else default_url).strip().rstrip("/")
        if self.url and "://" not in self.url:
            self.url = f"http://{self.url}"
        self.api_key = (api_key if api_key is not None else default_key).strip()
        self.timeout = timeout
        self._catalog_cache: Optional[List[Dict[str, Any]]] = None
        self._cache_ts: float = 0.0
        self._queue_cache: Optional[List[Dict[str, Any]]] = None
        self._queue_ts: float = 0.0

    def _endpoint_items(self) -> str:
        return "/api/v3/movie" if self.service == "radarr" else "/api/v3/series"

    def _get_json(self, path: str) -> Any:
        if not self.url:
            raise ValueError(f"{self.service.capitalize()} URL is empty")
        if not self.api_key:
            raise ValueError(f"{self.service.capitalize()} API key is missing")
        full_url = f"{self.url}{path}"
        req = Request(
            full_url,
            headers={
                "X-Api-Key": self.api_key,
                "Accept": "application/json",
                "User-Agent": "Transmutator-V2/0.9",
            },
            method="GET",
        )
        try:
            with urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw)
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError(f"Authentication failed (HTTP {exc.code})") from None
            raise RuntimeError(f"HTTP {exc.code} from {self.url}") from None
        except URLError as exc:
            reason = getattr(exc, "reason", str(exc))
            raise RuntimeError(f"Connection failed: {reason}") from None

    def test_connection(self) -> Dict[str, Any]:
        """Validate URL + API key against /api/v3/system/status and count library items."""
        try:
            status = self._get_json("/api/v3/system/status")
            items = self._get_json(self._endpoint_items())
            count = len(items) if isinstance(items, list) else 0
            return {
                "success": True,
                "service": self.service,
                "url": self.url,
                "app_name": status.get("appName") or self.service.capitalize(),
                "version": status.get("version", "unknown"),
                "item_count": count,
            }
        except Exception as exc:
            return {
                "success": False,
                "service": self.service,
                "url": self.url,
                "error": str(exc),
            }

    def ping(self) -> Dict[str, Any]:
        """Fast health check against /api/v3/system/status."""
        return self._get_json("/api/v3/system/status")

    def fetch_queue(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """Fetch active download queue records with embedded movie/series metadata."""
        now = time.monotonic()
        if not force_refresh and self._queue_cache is not None and (now - self._queue_ts) < 30.0:
            return self._queue_cache
        inc = "includeMovie=true" if self.service == "radarr" else "includeSeries=true"
        data = self._get_json(f"/api/v3/queue?pageSize=250&{inc}")
        records = data.get("records", []) if isinstance(data, dict) else []
        self._queue_cache = records if isinstance(records, list) else []
        self._queue_ts = now
        return self._queue_cache

    def parse_release(self, release_title: str) -> Optional[Dict[str, Any]]:
        """Ask Radarr/Sonarr's native parser (/api/v3/parse) to resolve a release filename/folder."""
        if not release_title.strip():
            return None
        data = self._get_json(f"/api/v3/parse?title={quote(release_title)}")
        if not isinstance(data, dict):
            return None
        key = "movie" if self.service == "radarr" else "series"
        entity = data.get(key)
        return entity if isinstance(entity, dict) and entity.get("title") else None

    def _format_entity_result(self, entry: Dict[str, Any], fallback_title: str, score: int = 100) -> Dict[str, Any]:
        vo_lang = extract_arr_original_language(entry)
        return {
            "title": entry.get("title") or fallback_title,
            "year": entry.get("year"),
            "vo_lang": vo_lang,
            "vo_name": language_display_name(vo_lang) if vo_lang else None,
            "source": self.service,
            "score": score,
        }

    def fetch_catalog(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """Return cached list of movies/series from Radarr/Sonarr."""
        now = time.monotonic()
        if not force_refresh and self._catalog_cache is not None and (now - self._cache_ts) < 60.0:
            return self._catalog_cache
        data = self._get_json(self._endpoint_items())
        self._catalog_cache = data if isinstance(data, list) else []
        self._cache_ts = now
        return self._catalog_cache

    def match_media(
        self,
        media_path: Path,
        category_root: Optional[Path] = None,
        catalog: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Match a local torrent/TMP media file to a Radarr movie or Sonarr series.

        Cascade in live mode (catalog is None):
          1. Active queue (/api/v3/queue) matching outputPath or release title
          2. Native Arr release parser (/api/v3/parse?title=...) — handles localized/scene titles
          3. Full catalog scan (/api/v3/movie or /api/v3/series)
        """
        candidates_raw: List[str] = [media_path.name]
        if category_root is not None:
            try:
                rel = media_path.relative_to(category_root)
                if len(rel.parts) > 1:
                    candidates_raw.insert(0, rel.parts[0])
            except ValueError:
                pass
        elif media_path.parent.name:
            candidates_raw.insert(0, media_path.parent.name)

        if catalog is None:
            entity_key = "movie" if self.service == "radarr" else "series"
            cand_low = {c.lower() for c in candidates_raw}
            cand_stems_low = {Path(c).stem.lower() for c in candidates_raw}

            # 1. Active download queue match
            try:
                for rec in self.fetch_queue():
                    if not isinstance(rec, dict):
                        continue
                    entity = rec.get(entity_key)
                    if not isinstance(entity, dict):
                        continue
                    q_title = str(rec.get("title") or "").strip()
                    q_out = str(rec.get("outputPath") or "").strip()
                    q_out_name = Path(q_out).name.lower() if q_out else ""
                    if (
                        q_title.lower() in cand_low
                        or Path(q_title).stem.lower() in cand_stems_low
                        or (q_out_name and (q_out_name in cand_low or Path(q_out_name).stem in cand_stems_low))
                    ):
                        return self._format_entity_result(entity, media_path.stem, score=100)
            except Exception:
                pass

            # 2. Native Radarr/Sonarr release parser (/api/v3/parse)
            for raw in candidates_raw:
                try:
                    parsed_entity = self.parse_release(raw)
                    if parsed_entity is not None:
                        return self._format_entity_result(parsed_entity, media_path.stem, score=98)
                except Exception:
                    continue

        entries = catalog if catalog is not None else self.fetch_catalog()
        if not entries:
            return None

        is_series = self.service == "sonarr"

        queries = [parse_media_query(raw, is_series=is_series) for raw in candidates_raw]
        file_basename_low = media_path.name.lower()
        file_stem_low = media_path.stem.lower()

        best_score = 0
        best_entry: Optional[Dict[str, Any]] = None

        for entry in entries:
            score = 0
            entry_year = entry.get("year")

            # 1. Direct file/scene/folder match
            movie_file = entry.get("movieFile") or {}
            if isinstance(movie_file, dict):
                rel_path = str(movie_file.get("relativePath") or "").lower()
                scene_name = str(movie_file.get("sceneName") or "").lower()
                if rel_path and Path(rel_path).name == file_basename_low:
                    score = max(score, 100)
                elif scene_name and scene_name == file_stem_low:
                    score = max(score, 95)

            entry_path = str(entry.get("path") or entry.get("folderName") or "")
            if entry_path:
                folder_base = clean_title_tokens(Path(entry_path).name)
                for q_title, _ in queries:
                    if q_title and folder_base and q_title == folder_base:
                        score = max(score, 85)

            # 2. Title & alternate titles match
            title_variants: List[str] = []
            for key in ("title", "originalTitle", "sortTitle"):
                val = entry.get(key)
                if isinstance(val, str) and val.strip():
                    title_variants.append(clean_title_tokens(val))
            clean_field = entry.get("cleanTitle")
            if isinstance(clean_field, str) and clean_field.strip():
                title_variants.append(clean_field.lower().strip())

            for alt in entry.get("alternateTitles") or []:
                if isinstance(alt, dict) and alt.get("title"):
                    title_variants.append(clean_title_tokens(str(alt["title"])))

            for q_title, q_year in queries:
                if not q_title:
                    continue
                q_nospace = q_title.replace(" ", "")
                for variant in title_variants:
                    if not variant:
                        continue
                    v_nospace = variant.replace(" ", "")
                    if q_title == variant or q_nospace == v_nospace:
                        candidate_score = 80
                        if q_year and isinstance(entry_year, int):
                            if abs(q_year - entry_year) <= 1:
                                candidate_score += 15
                            else:
                                candidate_score -= 35
                        score = max(score, candidate_score)
                    elif q_year and isinstance(entry_year, int) and abs(q_year - entry_year) <= 1:
                        q_set = set(q_title.split())
                        v_set = set(variant.split())
                        if q_set and v_set:
                            overlap = len(q_set & v_set) / max(len(q_set), len(v_set))
                            if overlap >= 0.75:
                                score = max(score, int(65 * overlap) + 15)

            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry is None or best_score < 60:
            return None

        vo_lang = extract_arr_original_language(best_entry)
        return {
            "title": best_entry.get("title") or media_path.stem,
            "year": best_entry.get("year"),
            "vo_lang": vo_lang,
            "vo_name": language_display_name(vo_lang) if vo_lang else None,
            "source": self.service,
            "score": best_score,
        }
