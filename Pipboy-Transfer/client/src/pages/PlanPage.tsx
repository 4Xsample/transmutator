import { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "wouter";
import {
  ArrowLeft,
  Play,
  GripVertical,
  ArrowUp,
  ArrowDown,
  Plus,
  X,
  CopyCheck,
  RefreshCw,
} from "lucide-react";
import Layout from "@/components/Layout";
import { Button } from "@/components/ui/button";
import {
  ExecutionPlan,
  fetchExecutionPlan,
  formatBackendCategory,
  PlanAudioTrack,
  PlanVideoItem,
  startPipeline,
} from "@/lib/api";

export default function PlanPage() {
  const [, setLocation] = useLocation();
  const [plan, setPlan] = useState<ExecutionPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string>("");

  // Per-item selected track hb_index array in output order
  const [selectedMap, setSelectedMap] = useState<Record<string, number[]>>({});
  // Expanded [+] drawer state per item
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  // Optional skipped items
  const [excludedIds, setExcludedIds] = useState<Record<string, boolean>>({});
  // Drag-and-drop context inside an item's track drawer
  const [dragState, setDragState] = useState<{ itemId: string; fromIdx: number } | null>(null);
  const [dragOverKey, setDragOverKey] = useState<string | null>(null);

  const loadPlan = async () => {
    setLoading(true);
    setError("");
    try {
      const data = await fetchExecutionPlan();
      setPlan(data);
      const initialSelected: Record<string, number[]> = {};
      for (const item of data.video_items) {
        initialSelected[item.id] = [...item.selected_tracks];
      }
      setSelectedMap(initialSelected);
      setExcludedIds({});
    } catch (err: any) {
      setError(err?.message || "Failed to build execution plan");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadPlan();
  }, []);

  const toggleExpand = (itemId: string) => {
    setExpandedIds((prev) => ({ ...prev, [itemId]: !prev[itemId] }));
  };

  const toggleExclude = (itemId: string) => {
    setExcludedIds((prev) => ({ ...prev, [itemId]: !prev[itemId] }));
  };

  const removeTrack = (itemId: string, hbIndex: number) => {
    setSelectedMap((prev) => {
      const cur = prev[itemId] || [];
      if (cur.length <= 1) return prev;
      return { ...prev, [itemId]: cur.filter((id) => id !== hbIndex) };
    });
  };

  const addTrack = (itemId: string, hbIndex: number) => {
    setSelectedMap((prev) => {
      const cur = prev[itemId] || [];
      if (cur.includes(hbIndex)) return prev;
      return { ...prev, [itemId]: [...cur, hbIndex] };
    });
  };

  const moveTrack = (itemId: string, fromIdx: number, toIdx: number) => {
    setSelectedMap((prev) => {
      const cur = [...(prev[itemId] || [])];
      if (fromIdx < 0 || toIdx < 0 || fromIdx >= cur.length || toIdx >= cur.length || fromIdx === toIdx) {
        return prev;
      }
      const [moved] = cur.splice(fromIdx, 1);
      cur.splice(toIdx, 0, moved);
      return { ...prev, [itemId]: cur };
    });
  };

  const applyToSeries = (sourceItem: PlanVideoItem) => {
    if (!plan || !sourceItem.series_group) return;
    const sourceTracks = selectedMap[sourceItem.id] || [];
    const byIdxSource = new Map(sourceItem.tracks.map((t) => [t.hb_index, t]));
    const desiredSignature = sourceTracks
      .map((idx) => byIdxSource.get(idx))
      .filter((t): t is PlanAudioTrack => Boolean(t));

    setSelectedMap((prev) => {
      const next = { ...prev };
      for (const sibling of plan.video_items) {
        if (sibling.id === sourceItem.id || sibling.series_group !== sourceItem.series_group) continue;
        const matched: number[] = [];
        for (const srcTrack of desiredSignature) {
          // Match by exact hb_index & lang_code first, else by lang_code & non-commentary
          const exact = sibling.tracks.find(
            (cand) =>
              cand.hb_index === srcTrack.hb_index &&
              cand.lang_code === srcTrack.lang_code &&
              !matched.includes(cand.hb_index),
          );
          if (exact) {
            matched.push(exact.hb_index);
            continue;
          }
          const byLang = sibling.tracks.find(
            (cand) =>
              cand.lang_code === srcTrack.lang_code &&
              cand.is_commentary === srcTrack.is_commentary &&
              !matched.includes(cand.hb_index),
          );
          if (byLang) {
            matched.push(byLang.hb_index);
          }
        }
        if (matched.length > 0) {
          next[sibling.id] = matched;
        }
      }
      return next;
    });
  };

  const seriesCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const item of plan?.video_items || []) {
      if (item.series_group) {
        counts[item.series_group] = (counts[item.series_group] || 0) + 1;
      }
    }
    return counts;
  }, [plan]);

  const activeVideoCount = useMemo(() => {
    if (!plan) return 0;
    return plan.video_items.filter((item) => !excludedIds[item.id]).length;
  }, [plan, excludedIds]);

  const hasAnyWork = useMemo(() => {
    if (!plan) return false;
    if (activeVideoCount > 0) return true;
    if (plan.music_summary.enabled && plan.music_summary.total_tracks > 0) return true;
    if (plan.transfer_summary.import_only_files > 0 || plan.transfer_summary.send_ready_files > 0) return true;
    return (
      plan.transfer_summary.import_categories.length > 0 ||
      plan.transfer_summary.send_categories.length > 0
    );
  }, [plan, activeVideoCount]);

  const handleConfirmStart = async () => {
    if (!plan) return;
    setStarting(true);
    try {
      const excludedList = Object.entries(excludedIds)
        .filter(([, skipped]) => skipped)
        .map(([id]) => id);
      await startPipeline({
        pipeline_selection: plan.selection,
        audio_plan: selectedMap,
        excluded_ids: excludedList,
      });
      setLocation("/process/all/all");
    } catch (err: any) {
      setError(err?.message || "Failed to start pipeline");
    } finally {
      setStarting(false);
    }
  };

  const priorityBanner = (plan?.audio_priority || ["cat", "spa", "vo"])
    .map((p) => p.toUpperCase())
    .join(" → ");

  const voLookupStatus = useMemo(() => {
    if (!plan) return "SCANNING...";
    const parts: string[] = [];
    if (plan.services.radarr.enabled) {
      parts.push(plan.services.radarr.online ? "RADARR: ONLINE" : "RADARR: OFFLINE");
    }
    if (plan.services.sonarr.enabled) {
      parts.push(plan.services.sonarr.online ? "SONARR: ONLINE" : "SONARR: OFFLINE");
    }
    if (parts.length === 0) {
      return "RADARR / SONARR: DESACTIVATS (ACTIVA'LS A SETTINGS PER DETECTAR LA VO)";
    }
    return parts.join(" · ");
  }, [plan]);

  return (
    <Layout>
      <div className="h-full min-h-0 flex flex-col p-4 overflow-hidden">
        <div className="w-full max-w-4xl mx-auto flex-1 min-h-0 overflow-y-auto overflow-x-hidden pr-2 pb-6">
          <div className="bg-[#142414] text-primary px-6 py-7 md:px-8 border-2 border-primary/45 shadow-[0_0_30px_rgba(16,255,16,0.12)] w-full font-mono relative">
            {/* Header */}
            <div className="text-center border-b border-dashed border-primary/40 pb-4 mb-5">
              <div className="text-xs tracking-[0.25em] text-primary/55 mb-1">
                ============================================
              </div>
              <h1 className="text-3xl md:text-4xl font-display tracking-[0.18em] glow-text uppercase">
                PRE-FLIGHT SEQUENCE
              </h1>
              <div className="text-xs tracking-[0.25em] text-primary/55 mt-1">
                ============================================
              </div>
              <div className="text-[11px] text-primary/70 tracking-wider mt-2 uppercase">
                {voLookupStatus} · PRIORITAT: {priorityBanner}
              </div>
            </div>

            {loading && (
              <div className="py-14 text-center text-sm uppercase tracking-widest animate-pulse">
                Analitzant contenidors i pistes d'àudio...
              </div>
            )}

            {error && (
              <div className="my-4 border border-red-500/60 bg-red-950/30 p-3 text-xs text-red-400">
                ERROR: {error}
              </div>
            )}

            {!loading && plan && (
              <div className="space-y-2">
                {/* Column Legend */}
                {plan.video_items.length > 0 && (
                  <div className="flex justify-between text-[11px] uppercase tracking-[0.16em] text-primary/55 pb-2 border-b border-primary/25">
                    <span>[+/-] Títol i Resolució</span>
                    <span>Àudios (en ordre final)</span>
                  </div>
                )}

                {/* Video Items */}
                {plan.video_items.map((item) => {
                  const isOpen = Boolean(expandedIds[item.id]);
                  const isSkipped = Boolean(excludedIds[item.id]);
                  const chosenIndices = selectedMap[item.id] || [];
                  const trackByIdx = new Map(item.tracks.map((t) => [t.hb_index, t]));
                  const chosenTracks = chosenIndices
                    .map((idx) => trackByIdx.get(idx))
                    .filter((t): t is PlanAudioTrack => Boolean(t));
                  const discardedTracks = item.tracks.filter((t) => !chosenIndices.includes(t.hb_index));
                  const siblingCount = item.series_group ? seriesCounts[item.series_group] || 0 : 0;

                  return (
                    <div
                      key={item.id}
                      className={`py-2.5 border-b border-dashed border-primary/20 transition-opacity ${
                        isSkipped ? "opacity-45" : ""
                      }`}
                    >
                      {/* Summary Row */}
                      <div className="flex items-start gap-2.5 text-sm leading-relaxed">
                        <button
                          type="button"
                          onClick={() => toggleExpand(item.id)}
                          className={`w-6 h-6 shrink-0 mt-0.5 border font-bold text-sm leading-none flex items-center justify-center transition-all cursor-pointer ${
                            isOpen
                              ? "bg-primary text-black border-primary shadow-[0_0_8px_rgba(16,255,16,0.6)]"
                              : "bg-primary/10 text-primary border-primary/55 hover:bg-primary hover:text-black"
                          }`}
                          title={isOpen ? "Tancar pistes" : "Veure i editar pistes d'àudio"}
                        >
                          {isOpen ? "−" : "+"}
                        </button>

                        <div
                          onClick={() => toggleExpand(item.id)}
                          className="flex items-baseline gap-2 min-w-0 cursor-pointer max-w-[58%]"
                        >
                          <span className={`font-bold truncate ${isSkipped ? "line-through" : ""}`} title={item.name}>
                            {item.display_title}
                          </span>
                          <span className="text-[11px] px-1.5 py-0.5 border border-primary/45 bg-black/40 text-primary/85 shrink-0">
                            {item.target_resolution}
                          </span>
                          {item.category === "tv-sonarr" && (
                            <span className="text-[10px] text-primary/50 uppercase shrink-0 hidden sm:inline">
                              TV
                            </span>
                          )}
                        </div>

                        {/* Dashed Leader + Stacked Languages */}
                        <div className="flex-1 flex flex-col gap-0.5 min-w-[140px]">
                          {isSkipped ? (
                            <div className="flex items-baseline gap-2 w-full">
                              <span className="flex-1 border-b border-dashed border-primary/25 -translate-y-1" />
                              <span className="text-xs uppercase text-primary/50">OMÈS</span>
                            </div>
                          ) : chosenTracks.length > 0 ? (
                            chosenTracks.map((track, idx) => (
                              <div
                                key={track.hb_index}
                                className="flex items-baseline gap-2 w-full"
                                style={idx > 0 ? { paddingLeft: idx % 2 === 1 ? "22px" : "10px" } : undefined}
                              >
                                <span className="flex-1 border-b border-dashed border-primary/35 min-w-[16px] -translate-y-1" />
                                <span className="whitespace-nowrap text-right">
                                  {track.name}
                                  {track.is_vo && (
                                    <span className="ml-1.5 text-[10px] px-1 border border-primary bg-primary/15 uppercase">
                                      VO
                                    </span>
                                  )}
                                </span>
                              </div>
                            ))
                          ) : (
                            <div className="flex items-baseline gap-2 w-full">
                              <span className="flex-1 border-b border-dashed border-primary/35 -translate-y-1" />
                              <span className="text-xs text-primary/60">Preset per defecte</span>
                            </div>
                          )}
                        </div>
                      </div>

                      {/* Warnings */}
                      {!isSkipped &&
                        item.warnings.map((warn, wIdx) => (
                          <div key={wIdx} className="ml-8 mt-1 text-[11px] text-amber-400">
                            ⚠ {warn}
                          </div>
                        ))}

                      {/* Expandable Audio Track Drawer */}
                      {isOpen && (
                        <div className="ml-8 mt-3 p-3.5 bg-black/55 border border-primary/35 space-y-3">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] uppercase tracking-wider text-primary/65">
                            <span>
                              Pistes seleccionades — arrossega per reordenar ({chosenTracks.length})
                            </span>
                            <div className="flex items-center gap-2">
                              {siblingCount > 1 && (
                                <button
                                  type="button"
                                  onClick={() => applyToSeries(item)}
                                  className="flex items-center gap-1 border border-primary/45 px-2 py-0.5 text-[10px] text-primary hover:bg-primary hover:text-black transition-colors cursor-pointer"
                                >
                                  <CopyCheck className="w-3 h-3" />
                                  Aplicar als {siblingCount} episodis
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => toggleExclude(item.id)}
                                className="border border-primary/35 px-2 py-0.5 text-[10px] text-primary/75 hover:bg-primary/20 cursor-pointer"
                              >
                                {isSkipped ? "Incloure a la passada" : "Ometre títol"}
                              </button>
                            </div>
                          </div>

                          {/* Active / Draggable Tracks */}
                          <div className="space-y-1.5">
                            {chosenTracks.map((track, idx) => {
                              const rowKey = `${item.id}:${track.hb_index}`;
                              const isDragging =
                                dragState?.itemId === item.id && dragState.fromIdx === idx;
                              const isDragOver = dragOverKey === rowKey;

                              return (
                                <div
                                  key={track.hb_index}
                                  draggable
                                  onDragStart={(e) => {
                                    setDragState({ itemId: item.id, fromIdx: idx });
                                    e.dataTransfer.effectAllowed = "move";
                                  }}
                                  onDragEnd={() => {
                                    setDragState(null);
                                    setDragOverKey(null);
                                  }}
                                  onDragOver={(e) => {
                                    if (dragState && dragState.itemId === item.id) {
                                      e.preventDefault();
                                      setDragOverKey(rowKey);
                                    }
                                  }}
                                  onDragLeave={() => {
                                    if (dragOverKey === rowKey) setDragOverKey(null);
                                  }}
                                  onDrop={(e) => {
                                    e.preventDefault();
                                    setDragOverKey(null);
                                    if (!dragState || dragState.itemId !== item.id) return;
                                    moveTrack(item.id, dragState.fromIdx, idx);
                                    setDragState(null);
                                  }}
                                  className={`flex items-center gap-2 px-2.5 py-1.5 border text-xs cursor-grab active:cursor-grabbing transition-all ${
                                    isDragging
                                      ? "opacity-40 border-dashed border-primary"
                                      : isDragOver
                                        ? "border-primary bg-primary/20 shadow-[0_0_10px_rgba(16,255,16,0.35)]"
                                        : "border-primary/40 bg-primary/10"
                                  }`}
                                >
                                  <GripVertical className="w-3.5 h-3.5 text-primary/55 shrink-0" />
                                  <span className="bg-primary text-black font-bold text-[10px] px-1.5 shrink-0">
                                    #{idx + 1}
                                  </span>
                                  <span className="font-bold">
                                    {track.name}
                                    {track.is_vo && (
                                      <span className="ml-1.5 text-[10px] px-1 border border-primary bg-primary/15 uppercase font-normal">
                                        VO
                                      </span>
                                    )}
                                  </span>
                                  <span className="text-[11px] text-primary/60 ml-auto truncate">
                                    {track.detail}
                                  </span>
                                  <div className="flex items-center gap-1 shrink-0">
                                    <button
                                      type="button"
                                      disabled={idx === 0}
                                      onClick={() => moveTrack(item.id, idx, idx - 1)}
                                      className="p-0.5 border border-primary/30 hover:bg-primary hover:text-black disabled:opacity-25 cursor-pointer"
                                      title="Pujar"
                                    >
                                      <ArrowUp className="w-3 h-3" />
                                    </button>
                                    <button
                                      type="button"
                                      disabled={idx === chosenTracks.length - 1}
                                      onClick={() => moveTrack(item.id, idx, idx + 1)}
                                      className="p-0.5 border border-primary/30 hover:bg-primary hover:text-black disabled:opacity-25 cursor-pointer"
                                      title="Baixar"
                                    >
                                      <ArrowDown className="w-3 h-3" />
                                    </button>
                                    <button
                                      type="button"
                                      disabled={chosenTracks.length <= 1}
                                      onClick={() => removeTrack(item.id, track.hb_index)}
                                      className="p-0.5 border border-primary/35 hover:bg-red-500 hover:border-red-500 hover:text-white disabled:opacity-25 cursor-pointer"
                                      title={
                                        chosenTracks.length <= 1
                                          ? "Cal conservar com a mínim 1 pista"
                                          : "Treure pista"
                                      }
                                    >
                                      <X className="w-3 h-3" />
                                    </button>
                                  </div>
                                </div>
                              );
                            })}
                          </div>

                          {/* Available / Discarded Pool */}
                          {discardedTracks.length > 0 && (
                            <div className="pt-2 border-t border-dashed border-primary/25 space-y-1.5">
                              <div className="text-[10px] uppercase tracking-wider text-primary/55">
                                Altres pistes disponibles a l'arxiu ({discardedTracks.length})
                              </div>
                              {discardedTracks.map((track) => (
                                <div
                                  key={track.hb_index}
                                  className="flex items-center gap-2 px-2.5 py-1 border border-primary/20 text-xs text-primary/60"
                                >
                                  <span>
                                    {track.name}
                                    {track.is_vo && (
                                      <span className="ml-1.5 text-[10px] px-1 border border-primary/60 uppercase">
                                        VO
                                      </span>
                                    )}
                                  </span>
                                  <span className="text-[11px] text-primary/45 ml-auto truncate">
                                    {track.detail}
                                  </span>
                                  <button
                                    type="button"
                                    onClick={() => addTrack(item.id, track.hb_index)}
                                    className="flex items-center gap-1 border border-primary/45 px-2 py-0.5 text-[11px] text-primary hover:bg-primary hover:text-black transition-colors cursor-pointer shrink-0"
                                  >
                                    <Plus className="w-3 h-3" /> Afegir
                                  </button>
                                </div>
                              ))}
                            </div>
                          )}

                          <div className="text-[10px] text-primary/45 flex justify-between pt-1">
                            <span>Arxiu: {item.name}</span>
                            <span>
                              Origen: {item.origin.toUpperCase()}
                              {item.source_resolution ? ` (${item.source_resolution})` : ""}
                              {item.vo_source ? ` · VO via ${item.vo_source.toUpperCase()}` : ""}
                            </span>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}

                {/* Music Summary Row */}
                {plan.music_summary.enabled && plan.music_summary.total_tracks > 0 && (
                  <div className="py-3 border-b border-dashed border-primary/25 flex items-baseline gap-3 text-sm">
                    <span className="font-bold">MÚSICA (Lidarr)</span>
                    <span className="text-[11px] px-1.5 py-0.5 border border-primary/45 bg-black/40">
                      {plan.music_summary.target_format} {plan.music_summary.target_bitrate}
                    </span>
                    <span className="flex-1 border-b border-dashed border-primary/35 -translate-y-1" />
                    <span>
                      {plan.music_summary.total_tracks} pistes ({plan.music_summary.lossless_to_convert} lossless)
                    </span>
                  </div>
                )}

                {/* Transfer-only Summary Rows */}
                {plan.transfer_summary.import_only_files > 0 && (
                  <div className="py-2.5 border-b border-dashed border-primary/25 flex items-baseline gap-3 text-sm">
                    <span className="font-bold">IMPORTACIÓ (Sense conversió)</span>
                    <span className="flex-1 border-b border-dashed border-primary/35 -translate-y-1" />
                    <span>{plan.transfer_summary.import_only_files} arxius</span>
                  </div>
                )}
                {plan.transfer_summary.send_ready_files > 0 && (
                  <div className="py-2.5 border-b border-dashed border-primary/25 flex items-baseline gap-3 text-sm">
                    <span className="font-bold">ENVIAMENT A PLEX</span>
                    <span className="flex-1 border-b border-dashed border-primary/35 -translate-y-1" />
                    <span>{plan.transfer_summary.send_ready_files} arxius preparats</span>
                  </div>
                )}

                {/* Empty Queue Notice */}
                {plan.video_items.length === 0 &&
                  plan.music_summary.total_tracks === 0 &&
                  plan.transfer_summary.import_only_files === 0 &&
                  plan.transfer_summary.send_ready_files === 0 && (
                    <div className="py-10 text-center text-sm text-primary/60">
                      No s'han detectat arxius pendents per a les fases seleccionades:
                      {" "}
                      {Object.entries(plan.selection)
                        .filter(([, s]) => s.importar || s.convertir || s.enviar)
                        .map(([c]) => formatBackendCategory(c as any))
                        .join(", ") || "CAP"}
                    </div>
                  )}

                {/* Footer Summary & Actions */}
                <div className="pt-5 mt-4 border-t border-dashed border-primary/45 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="text-xs text-primary/75 space-y-1">
                    <div>
                      VÍDEOS A CONVERTIR: <strong className="text-primary">{activeVideoCount}</strong>
                      {plan.video_items.length > activeVideoCount &&
                        ` (${plan.video_items.length - activeVideoCount} omesos)`}
                      {plan.music_summary.enabled && plan.music_summary.total_tracks > 0 &&
                        ` · MÚSICA: ${plan.music_summary.total_tracks}`}
                    </div>
                    <div className="text-[11px] text-primary/50">
                      Contenidor MP4 (H.264 + AAC 160k) · Fes clic a [+] per ajustar o reordenar pistes
                    </div>
                  </div>

                  <div className="flex items-center gap-3 self-end sm:self-auto">
                    <Link href="/">
                      <Button
                        type="button"
                        variant="outline"
                        className="border-primary/60 text-primary hover:bg-primary hover:text-black uppercase tracking-widest font-bold rounded-none"
                      >
                        <ArrowLeft className="w-4 h-4 mr-1.5" /> Back
                      </Button>
                    </Link>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => void loadPlan()}
                      disabled={loading || starting}
                      className="border-primary/40 text-primary hover:bg-primary hover:text-black rounded-none px-3"
                      title="Tornar a escanejar"
                    >
                      <RefreshCw className="w-4 h-4" />
                    </Button>
                    <Button
                      type="button"
                      disabled={loading || starting || !hasAnyWork}
                      onClick={handleConfirmStart}
                      className="bg-primary text-black hover:bg-primary/85 font-bold uppercase tracking-widest px-6 rounded-none shadow-[0_0_18px_rgba(16,255,16,0.28)]"
                    >
                      <Play className="w-4 h-4 mr-2 fill-current" />
                      {starting ? "Starting..." : "Initialize Operation"}
                    </Button>
                  </div>
                </div>
              </div>
            )}

            <div className="absolute -bottom-2 left-0 right-0 h-4 bg-[repeating-linear-gradient(45deg,transparent,transparent_5px,#142414_5px,#142414_10px)]" />
          </div>
        </div>
      </div>
    </Layout>
  );
}
