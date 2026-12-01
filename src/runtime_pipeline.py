"""
Runtime pipeline helpers for the Web UI and other non-TUI entry points.

This module centralizes:
- scan rows shown by the API
- mutable runtime state for a background pipeline execution
- start / stop / pause / resume controls backed by ProcessHandle
"""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .arr_client import ArrServiceClient, language_display_name, parse_media_query
from .audio_tracks import probe_media_file, select_audio_tracks
from .config import Config, get_arr_config, get_pipeline_selection
from .converter import ConversionResult, MediaConverter, ProcessHandle
from .file_detector import FileDetector, MediaFile, MediaType
from .pipeline import ExtractPhase, LoadPhase
from .qbittorrent import QBittorrentClient
from .report import ReportData, list_reports, load_report_json, save_report, save_report_json


def scan_pipeline_files() -> List[Dict[str, Any]]:
    """Scan TMP and torrent sources and return API-friendly file rows."""
    tmp_by_cat = FileDetector.scan_all_categories()
    tmp_keys: set[tuple[str, str]] = set()
    all_media: List[MediaFile] = []

    for cat, files in tmp_by_cat.items():
        for media in files:
            all_media.append(media)
            try:
                rel = str(media.path.relative_to(Config.get_tmp_path(cat)))
            except ValueError:
                rel = media.path.name
            tmp_keys.add((cat, rel))

    rows: List[Dict[str, Any]] = []

    if Config.TORRENT_BASE.exists():
        try:
            tor_by_cat = FileDetector.scan_torrent_sources()
        except Exception:
            tor_by_cat = {}
        for cat, files in tor_by_cat.items():
            for media in files:
                try:
                    rel = str(media.path.relative_to(Config.get_torrent_path(cat)))
                except ValueError:
                    rel = media.path.name
                already = (cat, rel) in tmp_keys
                rows.append(
                    {
                        "id": f"{cat}:{rel}",
                        "path": str(media.path),
                        "name": media.path.name,
                        "category": cat,
                        "status": "done" if already else "pending",
                        "progress": 100.0 if already else 0.0,
                    }
                )

    if not rows:
        for media in all_media:
            rows.append(
                {
                    "id": f"{media.category}:{media.path}",
                    "path": str(media.path),
                    "name": media.path.name,
                    "category": media.category,
                    "status": "done",
                    "progress": 100.0,
                }
            )

    return rows


def media_plan_key(category: str, file_path: Path) -> str:
    """Stable identifier across Torrent source and TMP staging for a media file."""
    for base in (Config.get_tmp_path(category), Config.get_torrent_path(category)):
        try:
            rel = file_path.relative_to(base)
            return f"{category}:{rel.as_posix()}"
        except ValueError:
            continue
    return f"{category}:{file_path.name}"


def _format_plan_title(
    media: MediaFile,
    category_root: Path,
    arr_match: Optional[Dict[str, Any]],
) -> Tuple[str, Optional[str]]:
    """Return (display_title, series_group) for a video item in the pre-flight plan."""
    if media.category == "tv-sonarr":
        ep_match = re.search(r"\b(S\d{1,2}E\d{1,3}|\d{1,2}x\d{2})\b", media.path.name, re.IGNORECASE)
        ep_tag = ep_match.group(1).upper() if ep_match else ""
        if arr_match and arr_match.get("title"):
            base_title = str(arr_match["title"])
        else:
            q_title, _ = parse_media_query(media.path.name, is_series=True)
            base_title = q_title.title() if q_title else media.path.stem
        group_slug = re.sub(r"[^a-z0-9]+", "-", base_title.lower()).strip("-") or "series"
        display = f"{base_title} — {ep_tag}" if ep_tag else f"{base_title} ({media.path.name})"
        return display, f"tv-sonarr:{group_slug}"

    if arr_match and arr_match.get("title"):
        year = arr_match.get("year")
        title = str(arr_match["title"])
        return (f"{title} ({year})" if year else title), None

    # Fallback to folder or filename query
    raw_candidate = media.path.name
    try:
        rel = media.path.relative_to(category_root)
        if len(rel.parts) > 1:
            raw_candidate = rel.parts[0]
    except ValueError:
        pass
    q_title, q_year = parse_media_query(raw_candidate, is_series=False)
    if q_title:
        pretty = q_title.title()
        return (f"{pretty} ({q_year})" if q_year else pretty), None
    return media.path.stem, None


def build_execution_plan(
    selection: Optional[Dict[str, Dict[str, bool]]] = None,
) -> Dict[str, Any]:
    """
    Inspect pending/staged files and build a pre-flight execution plan:
    - probes video containers via ffprobe
    - resolves VO language via Radarr / Sonarr (with container/heuristic fallbacks)
    - proposes ordered audio tracks per video item
    - summarizes music & transfer-only tasks
    """
    sel = selection or get_pipeline_selection()
    arr_cfg = get_arr_config()
    priority = arr_cfg["audio_priority"]

    cats_import = [cat for cat in sel if sel.get(cat, {}).get("importar", False)]
    cats_convert = [cat for cat in sel if sel.get(cat, {}).get("convertir", False)]
    cats_send = [cat for cat in sel if sel.get(cat, {}).get("enviar", False)]

    services_status: Dict[str, Any] = {
        "radarr": {"enabled": Config.RADARR_ENABLED, "online": False, "count": 0, "error": ""},
        "sonarr": {"enabled": Config.SONARR_ENABLED, "online": False, "count": 0, "error": ""},
    }

    radarr_client: Optional[ArrServiceClient] = None
    if "radarr" in cats_convert and Config.RADARR_ENABLED and Config.RADARR_API_KEY:
        radarr_client = ArrServiceClient("radarr")
        try:
            radarr_client.ping()
            services_status["radarr"]["online"] = True
        except Exception as exc:
            services_status["radarr"]["error"] = str(exc)
            radarr_client = None

    sonarr_client: Optional[ArrServiceClient] = None
    if "tv-sonarr" in cats_convert and Config.SONARR_ENABLED and Config.SONARR_API_KEY:
        sonarr_client = ArrServiceClient("sonarr")
        try:
            sonarr_client.ping()
            services_status["sonarr"]["online"] = True
        except Exception as exc:
            services_status["sonarr"]["error"] = str(exc)
            sonarr_client = None

    # Gather conversion candidates across TMP and (if importar enabled) Torrent
    candidates: Dict[str, Tuple[MediaFile, Path, str]] = {}
    for cat in cats_convert:
        tmp_root = Config.get_tmp_path(cat)
        if tmp_root.exists():
            for mf in FileDetector.scan_directory(tmp_root, cat):
                key = media_plan_key(cat, mf.path)
                candidates[key] = (mf, tmp_root, "tmp")

        if cat in cats_import and Config.TORRENT_BASE.exists():
            tor_root = Config.get_torrent_path(cat)
            if tor_root.exists():
                for mf in FileDetector.scan_directory(tor_root, cat):
                    key = media_plan_key(cat, mf.path)
                    if key not in candidates:
                        candidates[key] = (mf, tor_root, "torrent")

    video_items: List[Dict[str, Any]] = []
    music_total = 0
    music_lossless = 0

    for key in sorted(candidates.keys()):
        mf, cat_root, origin = candidates[key]
        if mf.media_type == MediaType.AUDIO:
            music_total += 1
            if mf.path.suffix.lower() in Config.AUDIO_LOSSLESS_EXTENSIONS:
                music_lossless += 1
            continue

        if mf.media_type != MediaType.VIDEO:
            continue

        arr_match: Optional[Dict[str, Any]] = None
        if mf.category == "radarr" and radarr_client is not None:
            arr_match = radarr_client.match_media(mf.path, category_root=cat_root)
        elif mf.category == "tv-sonarr" and sonarr_client is not None:
            arr_match = sonarr_client.match_media(mf.path, category_root=cat_root)

        display_title, series_group = _format_plan_title(mf, cat_root, arr_match)
        probe = probe_media_file(mf.path)
        plan = select_audio_tracks(
            probe,
            category=mf.category,
            arr_vo_lang=arr_match.get("vo_lang") if arr_match else None,
            arr_source=arr_match.get("source") if arr_match else None,
            priority=priority,
        )

        video_items.append(
            {
                "id": key,
                "name": mf.path.name,
                "path": str(mf.path),
                "display_title": display_title,
                "category": mf.category,
                "series_group": series_group,
                "origin": origin,
                "source_resolution": plan.source_resolution,
                "target_resolution": plan.target_resolution,
                "vo_lang": plan.vo_lang,
                "vo_name": language_display_name(plan.vo_lang) if plan.vo_lang else None,
                "vo_source": plan.vo_source,
                "selected_tracks": plan.selected_indices,
                "tracks": [t.to_dict(vo_lang=plan.vo_lang) for t in plan.all_tracks],
                "warnings": plan.warnings,
            }
        )

    # Count import-only or send-only work when convertir is off for a selected category
    import_only_count = 0
    if Config.TORRENT_BASE.exists():
        for cat in cats_import:
            if cat in cats_convert:
                continue
            tor_root = Config.get_torrent_path(cat)
            if tor_root.exists():
                import_only_count += len(FileDetector.scan_directory(tor_root, cat))

    send_ready_count = 0
    for cat in cats_send:
        if cat in cats_convert:
            continue
        out_root = Config.get_output_path(cat)
        if out_root.exists():
            send_ready_count += len(FileDetector.scan_directory(out_root, cat))

    return {
        "selection": sel,
        "audio_priority": priority,
        "services": services_status,
        "video_items": video_items,
        "music_summary": {
            "enabled": "lidarr" in cats_convert,
            "total_tracks": music_total,
            "lossless_to_convert": music_lossless,
            "target_format": Config.AUDIO_TARGET_FORMAT.upper(),
            "target_bitrate": Config.AUDIO_TARGET_BITRATE,
        },
        "transfer_summary": {
            "import_categories": cats_import,
            "convert_categories": cats_convert,
            "send_categories": cats_send,
            "import_only_files": import_only_count,
            "send_ready_files": send_ready_count,
        },
    }


class PipelineRunner:
    """Background runner for the pipeline, intended for the Web UI API."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._process_handle = ProcessHandle()
        self._reset_runtime()

    def _reset_runtime(self) -> None:
        self._pipeline_state = "idle"
        self._phase: Optional[str] = None
        self._files: List[Dict[str, Any]] = []
        self._results: List[Tuple[MediaFile, ConversionResult]] = []
        self._convert_queue: List[MediaFile] = []
        self._selection: Dict[str, Dict[str, bool]] = get_pipeline_selection()
        self._audio_plan: Dict[str, List[int]] = {}
        self._excluded_ids: set[str] = set()
        self._current_file = ""
        self._current_progress = 0.0
        self._current_eta = ""
        self._last_error = ""
        self._last_report: Optional[Dict[str, Any]] = None
        self._qbittorrent_actions: List[Dict[str, Any]] = []
        self._started_at: Optional[float] = None
        self._finished_at: Optional[float] = None
        self._stop_requested = False
        self._paused = False

    def scan(self) -> List[Dict[str, Any]]:
        rows = scan_pipeline_files()
        with self._lock:
            if self._pipeline_state not in {"running", "paused", "stopping"}:
                self._files = [dict(row) for row in rows]
        return rows

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "pipeline": self._pipeline_state,
                "phase": self._phase,
                "files": [dict(row) for row in self._files],
                "files_count": len(self._files),
                "current_file": self._current_file,
                "current_progress": self._current_progress,
                "current_eta": self._current_eta,
                "last_error": self._last_error,
                "started_at": self._started_at,
                "finished_at": self._finished_at,
                "selection": self._selection,
                "last_report": self._last_report,
                "qbittorrent": {
                    "enabled": Config.QBITTORRENT_ENABLED and Config.MODIFY_TORRENT_CATEGORY,
                    "actions": list(self._qbittorrent_actions),
                },
                "results": {
                    "ok": sum(1 for _, res in self._results if res.success),
                    "fail": sum(1 for _, res in self._results if not res.success),
                },
            }

    def start(
        self,
        selection: Optional[Dict[str, Dict[str, bool]]] = None,
        audio_plan: Optional[Mapping[str, Sequence[int]]] = None,
        excluded_ids: Optional[Sequence[str]] = None,
    ) -> bool:
        with self._lock:
            if self._pipeline_state in {"running", "paused", "stopping"}:
                return False
            self._reset_runtime()
            self._selection = selection or get_pipeline_selection()
            if audio_plan:
                self._audio_plan = {
                    str(k): [int(idx) for idx in idxs if int(idx) >= 1]
                    for k, idxs in audio_plan.items()
                    if idxs
                }
            if excluded_ids:
                self._excluded_ids = {str(item) for item in excluded_ids if item}
            self._files = scan_pipeline_files()
            self._pipeline_state = "running"
            self._started_at = time.time()
            self._thread = threading.Thread(
                target=self._run_pipeline,
                args=(self._selection,),
                daemon=True,
            )
            self._thread.start()
            return True

    def stop(self) -> bool:
        with self._lock:
            if self._pipeline_state not in {"running", "paused"}:
                return False
            self._stop_requested = True
            self._pipeline_state = "stopping"
            was_paused = self._paused
        if was_paused:
            self.resume()
        self._process_handle.kill()
        return True

    def pause(self) -> bool:
        with self._lock:
            if self._pipeline_state != "running" or self._paused:
                return False
            self._paused = True
            self._pipeline_state = "paused"
        self._process_handle.pause()
        return True

    def resume(self) -> bool:
        with self._lock:
            if self._pipeline_state != "paused" or not self._paused:
                return False
            self._paused = False
            self._pipeline_state = "running"
        self._process_handle.resume()
        return True

    def _set_phase(self, phase: Optional[str]) -> None:
        with self._lock:
            self._phase = phase

    def _set_files(self, rows: List[Dict[str, Any]]) -> None:
        with self._lock:
            self._files = [dict(row) for row in rows]

    def _update_row(self, category: str, filename: str, progress: float, status: Optional[str] = None) -> None:
        basename = Path(filename).name
        with self._lock:
            self._current_file = basename
            self._current_progress = progress
            for row in self._files:
                if row.get("category") == category and row.get("name") == basename:
                    row["progress"] = progress
                    if status:
                        row["status"] = status
                    break

    def _row_id_for_media(self, media: MediaFile) -> str:
        return f"{media.category}:{media.path}"

    def _transform_row_for_media(self, media: MediaFile) -> Dict[str, Any]:
        return {
            "id": self._row_id_for_media(media),
            "path": str(media.path),
            "name": media.path.name,
            "category": media.category,
            "status": "pending",
            "progress": 0.0,
        }

    def _set_error(self, message: str) -> None:
        with self._lock:
            self._last_error = message

    def _complete(self, state: str) -> None:
        with self._lock:
            self._pipeline_state = state
            self._phase = None
            self._finished_at = time.time()
            self._current_eta = ""

    def _reports_dir(self) -> Path:
        return Path(__file__).resolve().parent.parent / "reports"

    def _cleanup_converted_source(self, media: MediaFile) -> None:
        """Delete the converted source file from TMP and prune empty folders."""
        try:
            media.path.unlink()
        except FileNotFoundError:
            return
        except Exception as exc:
            self._set_error(f"Warning: failed to delete TMP source {media.path.name}: {exc}")
            return

        root = Config.get_tmp_path(media.category)
        parent = media.path.parent
        while parent != root and root in parent.parents:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent

    def _persist_report(self, state: str) -> None:
        if not self._results and state == "stopped":
            return
        data = ReportData(results=self._results, qbittorrent_actions=self._qbittorrent_actions)
        runtime = {
            "pipeline_state": state,
            "last_error": self._last_error,
            "started_at": self._started_at,
            "finished_at": self._finished_at,
            "selection": self._selection,
        }
        reports_dir = self._reports_dir()
        md_path = save_report(data, directory=reports_dir)
        json_path = save_report_json(data, directory=reports_dir, extra=runtime)
        with self._lock:
            self._last_report = {
                "markdown_path": str(md_path),
                "json_path": str(json_path),
                "timestamp": data.timestamp.isoformat(),
            }

    def _apply_qbittorrent_updates(self, delivered_media: Sequence[MediaFile]) -> None:
        """Move only torrents whose known batch was converted and delivered this run."""
        if not (Config.QBITTORRENT_ENABLED and Config.MODIFY_TORRENT_CATEGORY):
            self._qbittorrent_actions = []
            return

        if not delivered_media:
            self._qbittorrent_actions = []
            return

        client = QBittorrentClient()
        if not client.connect():
            self._qbittorrent_actions = [
                {
                    "success": False,
                    "media_name": media.path.name,
                    "source_category": Config.TORRENT_CATEGORIES.get(media.category, media.category),
                    "target_category": Config.PROCESSED_CATEGORY,
                    "error": client.last_error,
                    "error_kind": client.last_error_kind,
                }
                for media in delivered_media
            ]
            return

        actions: List[Dict[str, Any]] = []
        seen_batches: set[tuple[str, str]] = set()
        for media in delivered_media:
            batch_key = self._qbittorrent_batch_key(media)
            if batch_key in seen_batches:
                continue
            seen_batches.add(batch_key)
            actions.append(
                client.mark_processed_media(
                    media_name=media.path.name,
                    category=media.category,
                    target_category=Config.PROCESSED_CATEGORY,
                )
            )
        self._qbittorrent_actions = actions

    def _qbittorrent_batch_key(self, media: MediaFile) -> tuple[str, str]:
        """Group files that likely belong to the same torrent into one qB action."""
        try:
            relative = media.path.relative_to(Config.get_tmp_path(media.category))
            anchor = relative.parts[0] if relative.parts else media.path.name
            return (media.category, anchor)
        except ValueError:
            return (media.category, media.path.parent.name or media.path.name)

    def latest_report_payload(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            ref = dict(self._last_report) if self._last_report else None
        if not ref:
            history = self.report_history(limit=1)
            if not history:
                return None
            return self.report_payload(history[0]["id"])
        return self.report_payload(Path(ref["json_path"]).stem)

    def report_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Return compact metadata for persisted reports."""
        return list_reports(directory=self._reports_dir(), limit=limit)

    def report_payload(self, report_id: str) -> Optional[Dict[str, Any]]:
        """Return full payload for a persisted report by id."""
        json_path = self._reports_dir() / f"{report_id}.json"
        if not json_path.exists():
            return None
        return load_report_json(json_path)

    def reorder_transform_queue(self, ordered_ids: Sequence[str]) -> Dict[str, Any]:
        """Reorder pending transform items to match the requested visible order."""
        with self._lock:
            if self._phase != "transform":
                return self.snapshot()

            desired = [str(item) for item in ordered_ids]
            queue_by_id = {self._row_id_for_media(media): media for media in self._convert_queue}
            reordered = [queue_by_id[item_id] for item_id in desired if item_id in queue_by_id]
            leftovers = [media for media in self._convert_queue if self._row_id_for_media(media) not in desired]
            self._convert_queue = reordered + leftovers

            pending_rows_by_id = {
                row["id"]: dict(row)
                for row in self._files
                if row.get("status") == "pending" and row.get("id") in queue_by_id
            }
            ordered_pending_rows = [
                pending_rows_by_id[item_id]
                for item_id in desired
                if item_id in pending_rows_by_id
            ]
            ordered_pending_ids = {row["id"] for row in ordered_pending_rows}
            ordered_pending_rows.extend(
                row for row in pending_rows_by_id.values() if row["id"] not in ordered_pending_ids
            )

            static_rows = [dict(row) for row in self._files if row.get("status") != "pending"]
            self._files = static_rows + ordered_pending_rows

            return {
                "pipeline": self._pipeline_state,
                "phase": self._phase,
                "files": [dict(row) for row in self._files],
                "files_count": len(self._files),
                "current_file": self._current_file,
                "current_progress": self._current_progress,
                "current_eta": self._current_eta,
                "last_error": self._last_error,
                "started_at": self._started_at,
                "finished_at": self._finished_at,
                "selection": self._selection,
                "last_report": self._last_report,
                "qbittorrent": {
                    "enabled": Config.QBITTORRENT_ENABLED and Config.MODIFY_TORRENT_CATEGORY,
                    "actions": list(self._qbittorrent_actions),
                },
                "results": {
                    "ok": sum(1 for _, res in self._results if res.success),
                    "fail": sum(1 for _, res in self._results if not res.success),
                },
            }

    def _should_stop(self) -> bool:
        with self._lock:
            return self._stop_requested

    def _extract_rows(self, categories: Sequence[str]) -> List[Dict[str, Any]]:
        rows = scan_pipeline_files()
        if categories:
            return [row for row in rows if row["category"] in categories]
        return rows

    def _run_pipeline(self, selection: Dict[str, Dict[str, bool]]) -> None:
        try:
            cats_import = [cat for cat in selection if selection.get(cat, {}).get("importar", True)]
            cats_convert = [cat for cat in selection if selection.get(cat, {}).get("convertir", True)]
            cats_send = [cat for cat in selection if selection.get(cat, {}).get("enviar", True)]

            extract_rows = self._extract_rows(cats_import)
            pending_extract = [
                row for row in extract_rows
                if row.get("status") == "pending" and row.get("category") in cats_import
            ]
            self._set_files(extract_rows)

            if cats_import and pending_extract and Config.TORRENT_BASE.exists():
                self._set_phase("extract")

                def ext_cb(category: str, filename: str, pct: float) -> None:
                    status = "done" if pct >= 100.0 else "active"
                    self._update_row(category, filename, pct, status=status)

                result = ExtractPhase.extract_all(
                    progress_callback=ext_cb,
                    process_handle=self._process_handle,
                    categories=cats_import,
                )
                if not result.success and result.error:
                    self._set_error(result.error)
                    self._complete("error")
                    self._persist_report("error")
                    return

            if self._should_stop():
                self._complete("stopped")
                self._persist_report("stopped")
                return

            media_files: List[MediaFile] = []
            for files in FileDetector.scan_all_categories().values():
                media_files.extend(files)

            files_to_convert = [
                media
                for media in media_files
                if media.category in cats_convert
                and media_plan_key(media.category, media.path) not in self._excluded_ids
            ]
            files_to_convert.sort(key=lambda media: (media.category, str(media.path)))
            with self._lock:
                self._convert_queue = list(files_to_convert)
            self._set_phase("transform")
            self._set_files([self._transform_row_for_media(media) for media in files_to_convert])

            while True:
                with self._lock:
                    if not self._convert_queue:
                        break
                    media = self._convert_queue.pop(0)

                if self._should_stop():
                    self._complete("stopped")
                    self._persist_report("stopped")
                    return

                self._update_row(media.category, media.path.name, 0.0, status="active")

                def pcb(pct: float, eta: str, _category=media.category, _name=media.path.name) -> None:
                    with self._lock:
                        self._current_eta = eta
                    status = "done" if pct >= 100.0 else "active"
                    self._update_row(_category, _name, pct, status=status)

                plan_key = media_plan_key(media.category, media.path)
                override_tracks = self._audio_plan.get(plan_key)

                result = MediaConverter.convert(
                    media,
                    progress_callback=pcb,
                    process_handle=self._process_handle,
                    audio_tracks=override_tracks,
                )
                self._results.append((media, result))
                if result.success:
                    self._cleanup_converted_source(media)
                    self._update_row(media.category, media.path.name, 100.0, status="done")
                else:
                    self._update_row(media.category, media.path.name, 0.0, status="error")

            if self._should_stop():
                self._complete("stopped")
                self._persist_report("stopped")
                return

            load_rows = {
                (cat, rel): {"name": rel.name, "category": cat, "status": "pending", "progress": 0.0}
                for cat in cats_send
                for rel in LoadPhase.pending_files(cat)
            }
            self._set_phase("load")
            with self._lock:
                self._files = list(load_rows.values())

            delivered_outputs: set[tuple[str, Path]] = set()
            if load_rows:
                if not Config.PLEX_DESTINATION.is_dir():
                    self._set_error("Plex destination is not accessible")
                    self._complete("error")
                    self._persist_report("error")
                    return

                def load_cb(category: str, filename: str, pct: float) -> None:
                    with self._lock:
                        self._current_file = Path(filename).name
                        self._current_progress = pct
                        row = load_rows.get((category, Path(filename)))
                        if row is not None:
                            row.update(status="active", progress=pct)

                result = LoadPhase.load_all(
                    progress_callback=load_cb,
                    process_handle=self._process_handle,
                    categories=cats_send,
                )
                for (cat, rel), row in load_rows.items():
                    # Transfer progress alone does not confirm delivery to the receiver.
                    source = Config.get_output_path(cat) / rel
                    dest = Config.get_plex_path(cat) / rel
                    moved = not source.exists() and not source.is_symlink() and (dest.is_file() or dest.is_symlink())
                    if moved:
                        delivered_outputs.add((cat, source))
                    with self._lock:
                        row.update(status="done" if moved else "pending", progress=100.0 if moved else 0.0)
                if not self._should_stop() and (not result.success or len(delivered_outputs) != len(load_rows)):
                    self._set_error(result.error or "Some output files were not delivered to Plex")
                    self._complete("error")
                    self._persist_report("error")
                    return

            if self._should_stop():
                self._complete("stopped")
                self._persist_report("stopped")
                return

            delivered_media = [
                media for media, result in self._results
                if result.success and (media.category, result.output_path) in delivered_outputs
            ]
            delivered_sources = {(media.category, media.path) for media in delivered_media}
            blocked_batches = {
                self._qbittorrent_batch_key(media) for media in media_files
                if (media.category, media.path) not in delivered_sources
            }
            self._apply_qbittorrent_updates([
                media for media in delivered_media if self._qbittorrent_batch_key(media) not in blocked_batches
            ])
            self._complete("completed")
            self._persist_report("completed")
        except Exception as exc:
            self._set_error(str(exc))
            self._complete("error")
            self._persist_report("error")