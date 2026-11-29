import { apiRequest } from "./queryClient";

export type UiCategory = "music" | "series" | "movies";
export type BackendCategory = "lidarr" | "tv-sonarr" | "radarr";
export type PipelinePhase = "extract" | "transform" | "load" | null;
export type PipelineState =
  | "idle"
  | "running"
  | "paused"
  | "stopping"
  | "completed"
  | "stopped"
  | "error";

export interface PipelineSelection {
  importar: boolean;
  convertir: boolean;
  enviar: boolean;
}

export interface ArrServiceConfig {
  enabled: boolean;
  url: string;
  api_key: string;
}

export interface ApiConfig {
  paths: {
    torrent_base: string;
    tmp_staging: string;
    output_base: string;
    plex_destination: string;
  };
  qbittorrent: {
    enabled: boolean;
    host: string;
    port: number;
    url: string;
    username: string;
    password: string;
    api_key: string;
    api_key_header: string;
    processed_category: string;
    modify_torrent_category: boolean;
    categories: Record<BackendCategory, string>;
  };
  radarr: ArrServiceConfig;
  sonarr: ArrServiceConfig;
  audio_priority: string[];
  pipeline_selection: Record<BackendCategory, PipelineSelection>;
}

export interface ArrTestResult {
  success: boolean;
  service: string;
  url: string;
  app_name?: string;
  version?: string;
  item_count?: number;
  error?: string;
}

export interface PlanAudioTrack {
  hb_index: number;
  stream_index: number;
  lang_code: string;
  raw_lang: string;
  name: string;
  title: string;
  codec: string;
  channels: number;
  detail: string;
  is_vo: boolean;
  is_commentary: boolean;
  is_dub: boolean;
  is_latino: boolean;
}

export interface PlanVideoItem {
  id: string;
  name: string;
  path: string;
  display_title: string;
  category: BackendCategory;
  series_group: string | null;
  origin: "tmp" | "torrent";
  source_resolution: string;
  target_resolution: string;
  vo_lang: string | null;
  vo_name: string | null;
  vo_source: string | null;
  selected_tracks: number[];
  tracks: PlanAudioTrack[];
  warnings: string[];
}

export interface ExecutionPlan {
  selection: Record<BackendCategory, PipelineSelection>;
  audio_priority: string[];
  services: {
    radarr: { enabled: boolean; online: boolean; count: number; error: string };
    sonarr: { enabled: boolean; online: boolean; count: number; error: string };
  };
  video_items: PlanVideoItem[];
  music_summary: {
    enabled: boolean;
    total_tracks: number;
    lossless_to_convert: number;
    target_format: string;
    target_bitrate: string;
  };
  transfer_summary: {
    import_categories: BackendCategory[];
    convert_categories: BackendCategory[];
    send_categories: BackendCategory[];
    import_only_files: number;
    send_ready_files: number;
  };
}

export interface StatusFileRow {
  id: string;
  path?: string;
  name: string;
  category: BackendCategory;
  status: string;
  progress: number;
}

export interface PipelineStatus {
  pipeline: PipelineState;
  phase: PipelinePhase;
  files: StatusFileRow[];
  files_count: number;
  current_file: string;
  current_progress: number;
  current_eta: string;
  last_error: string;
  started_at: number | null;
  finished_at: number | null;
  selection: Record<BackendCategory, PipelineSelection>;
  results: {
    ok: number;
    fail: number;
  };
}

export interface PersistedReport {
  timestamp: string;
  extract_done: number;
  extract_total: number;
  load_done: number;
  load_total: number;
  summary: {
    total_results: number;
    successes: number;
    failures: number;
    success_rate: number;
    total_original_size: number;
    total_output_size: number;
    total_duration: number;
    space_saved: number;
    compression_ratio: number;
  };
  results: Array<{
    name: string;
    path: string;
    category: BackendCategory;
    media_type: string;
    success: boolean;
    error: string | null;
    duration_seconds: number | null;
    original_size: number | null;
    output_size: number | null;
    output_path: string | null;
  }>;
  runtime?: {
    pipeline_state?: string;
    last_error?: string;
    started_at?: number | null;
    finished_at?: number | null;
    selection?: Record<BackendCategory, PipelineSelection>;
  };
  by_category: Record<
    BackendCategory,
    {
      successes: number;
      failures: number;
      original_size: number;
      output_size: number;
      duration_seconds: number;
    }
  >;
  media_types: Record<string, number>;
  qbittorrent: {
    enabled: boolean;
    successes: number;
    failures: number;
    actions: Array<{
      success: boolean;
      media_name: string;
      source_category: string;
      target_category: string;
      torrent_name?: string;
      torrent_hash?: string;
      state?: string;
      error?: string;
    }>;
  };
}

export interface ReportHistoryItem {
  id: string;
  timestamp: string;
  pipeline_state: string;
  successes: number;
  failures: number;
  total_results: number;
  space_saved: number;
  total_duration: number;
  extract_done: number;
  extract_total: number;
  load_done: number;
  load_total: number;
  json_path: string;
}

export interface QBittorrentTestResult {
  success: boolean;
  url: string;
  version?: string;
  api_version?: string;
  categories_count?: number;
  categories?: string[];
  auth_mode?: string;
  error?: string;
}

export const uiToBackendCategory: Record<UiCategory, BackendCategory> = {
  music: "lidarr",
  series: "tv-sonarr",
  movies: "radarr",
};

export const backendToUiCategory: Record<BackendCategory, UiCategory> = {
  lidarr: "music",
  "tv-sonarr": "series",
  radarr: "movies",
};

export async function getConfig(): Promise<ApiConfig> {
  const res = await fetch("/api/config", { credentials: "include" });
  if (!res.ok) {
    throw new Error(`Failed to load config: ${res.status}`);
  }
  return res.json();
}

export async function saveConfig(payload: Partial<ApiConfig>): Promise<void> {
  await apiRequest("PUT", "/api/config", payload);
}

export async function getStatus(): Promise<PipelineStatus> {
  const res = await fetch("/api/status", { credentials: "include" });
  if (!res.ok) {
    throw new Error(`Failed to load status: ${res.status}`);
  }
  return res.json();
}

export async function getLatestReport(): Promise<PersistedReport> {
  const res = await fetch("/api/report/latest", { credentials: "include" });
  if (!res.ok) {
    throw new Error(`Failed to load report: ${res.status}`);
  }
  return res.json();
}

export async function getReportHistory(limit = 20): Promise<ReportHistoryItem[]> {
  const res = await fetch(`/api/report/history?limit=${limit}`, { credentials: "include" });
  if (!res.ok) {
    throw new Error(`Failed to load report history: ${res.status}`);
  }
  const payload = await res.json();
  return payload.reports as ReportHistoryItem[];
}

export async function getReportById(reportId: string): Promise<PersistedReport> {
  const res = await fetch(`/api/report/${encodeURIComponent(reportId)}`, { credentials: "include" });
  if (!res.ok) {
    throw new Error(`Failed to load report ${reportId}: ${res.status}`);
  }
  return res.json();
}

export async function testQBittorrent(payload: Partial<ApiConfig["qbittorrent"]>): Promise<QBittorrentTestResult> {
  const res = await apiRequest("POST", "/api/qbittorrent/test", payload);
  return res.json();
}

export async function testArrService(payload: {
  service: "radarr" | "sonarr";
  url: string;
  api_key: string;
}): Promise<ArrTestResult> {
  const res = await apiRequest("POST", "/api/arr/test", payload);
  return res.json();
}

export async function fetchExecutionPlan(
  pipeline_selection?: Record<BackendCategory, PipelineSelection>,
): Promise<ExecutionPlan> {
  const res = await apiRequest("POST", "/api/plan", pipeline_selection ? { pipeline_selection } : {});
  return res.json();
}

export interface StartPipelineOptions {
  pipeline_selection?: Record<BackendCategory, PipelineSelection>;
  audio_plan?: Record<string, number[]>;
  excluded_ids?: string[];
}

export async function startPipeline(
  optionsOrSelection?: StartPipelineOptions | Record<BackendCategory, PipelineSelection>,
): Promise<PipelineStatus> {
  let body: StartPipelineOptions = {};
  if (optionsOrSelection) {
    if ("pipeline_selection" in optionsOrSelection || "audio_plan" in optionsOrSelection || "excluded_ids" in optionsOrSelection) {
      body = optionsOrSelection as StartPipelineOptions;
    } else {
      body = { pipeline_selection: optionsOrSelection as Record<BackendCategory, PipelineSelection> };
    }
  }
  const res = await apiRequest("POST", "/api/pipeline/start", body);
  return res.json();
}

export async function stopPipeline(): Promise<PipelineStatus> {
  const res = await apiRequest("POST", "/api/pipeline/stop");
  return res.json();
}

export async function pausePipeline(): Promise<PipelineStatus> {
  const res = await apiRequest("POST", "/api/pipeline/pause");
  return res.json();
}

export async function resumePipeline(): Promise<PipelineStatus> {
  const res = await apiRequest("POST", "/api/pipeline/resume");
  return res.json();
}

export async function reorderPipeline(ordered_ids: string[]): Promise<PipelineStatus> {
  const res = await apiRequest("POST", "/api/pipeline/reorder", { ordered_ids });
  return res.json();
}

export function selectionFromApi(
  selection: Record<BackendCategory, PipelineSelection>,
): Record<UiCategory, { import: boolean; convert: boolean; send: boolean }> {
  return {
    music: {
      import: Boolean(selection.lidarr?.importar),
      convert: Boolean(selection.lidarr?.convertir),
      send: Boolean(selection.lidarr?.enviar),
    },
    series: {
      import: Boolean(selection["tv-sonarr"]?.importar),
      convert: Boolean(selection["tv-sonarr"]?.convertir),
      send: Boolean(selection["tv-sonarr"]?.enviar),
    },
    movies: {
      import: Boolean(selection.radarr?.importar),
      convert: Boolean(selection.radarr?.convertir),
      send: Boolean(selection.radarr?.enviar),
    },
  };
}

export function selectionToApi(
  selection: Record<UiCategory, { import: boolean; convert: boolean; send: boolean }>,
): Record<BackendCategory, PipelineSelection> {
  return {
    lidarr: {
      importar: selection.music.import,
      convertir: selection.music.convert,
      enviar: selection.music.send,
    },
    "tv-sonarr": {
      importar: selection.series.import,
      convertir: selection.series.convert,
      enviar: selection.series.send,
    },
    radarr: {
      importar: selection.movies.import,
      convertir: selection.movies.convert,
      enviar: selection.movies.send,
    },
  };
}

export function formatBackendCategory(category: BackendCategory): string {
  if (category === "lidarr") return "MUSICA";
  if (category === "tv-sonarr") return "SERIES";
  return "PELICULES";
}

export function formatBytes(bytes: number): string {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let idx = 0;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value.toFixed(1)} ${units[idx]}`;
}

export function formatTimestamp(value: string): string {
  return new Date(value).toLocaleString();
}

export function formatPercent(value: number): string {
  return `${value.toFixed(1)}%`;
}

export function formatDuration(seconds: number): string {
  if (!seconds || seconds <= 0) return "—";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}h ${String(m).padStart(2, "0")}m ${String(s).padStart(2, "0")}s`;
  if (m > 0) return `${m}m ${String(s).padStart(2, "0")}s`;
  return `${s}s`;
}
