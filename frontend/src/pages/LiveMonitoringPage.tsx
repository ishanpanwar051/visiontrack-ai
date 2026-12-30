import { useEffect, useState } from "react";
import { Play, RotateCcw, Square, Video } from "lucide-react";
import { api, apiUrl } from "@/services/api";
import { useWebSocket } from "@/hooks/useWebSocket";
import {
  DISPLAY_CLASS_NAME,
  SUPPORTED_CLASSES,
  type Camera,
} from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorBanner,
  Select,
} from "@/components/ui/primitives";

interface LiveTelemetry {
  type: string;
  fps: number;
  inference_ms: number;
  active_tracks: number;
  counts: { total_objects: number; person_count: number; vehicle_count: number; total_entry: number; total_exit: number };
  crowd: { current_person_count: number; density_level: string };
  speed_status: string;
  is_calibrated: boolean;
}

export function LiveMonitoringPage() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const selected = cameras.find((c) => c.id === selectedId) ?? null;

  const loadCameras = async () => {
    try {
      const list = await api.listCameras();
      setCameras(list);
      if (list.length > 0 && (selectedId === null || !list.some((c) => c.id === selectedId))) {
        setSelectedId(list[0].id);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    loadCameras();
  }, []);

  const { lastMessage: telemetry, connected: wsLive } = useWebSocket<LiveTelemetry>(
    selected && selected.status === "running" ? `/ws/live/${selected.id}` : null
  );

  const handleToggleRun = async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const updated =
        selected.status === "running"
          ? await api.stopCamera(selected.id)
          : await api.startCamera(selected.id);
      setCameras((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const updateConfig = async (patch: Record<string, unknown>) => {
    if (!selected) return;
    setError(null);
    try {
      const merged = { ...selected.config, ...patch };
      const updated = await api.updateCamera(selected.id, { config: merged });
      setCameras((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const toggleClass = (cls: string) => {
    if (!selected) return;
    const cur = selected.config.class_filter || [];
    const next = cur.includes(cls) ? cur.filter((x) => x !== cls) : [...cur, cls];
    updateConfig({ class_filter: next });
  };

  const handleReset = async () => {
    if (!selected) return;
    try {
      await api.resetCameraCounters(selected.id);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Live Monitoring</h1>
          <p className="text-xs text-muted">
            Real processed camera stream with YOLO detections, tracking IDs, trajectories, and live telemetry.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            className="w-56"
            value={selectedId ?? ""}
            onChange={(e) => setSelectedId(e.target.value ? Number(e.target.value) : null)}
          >
            {cameras.length === 0 ? <option value="">No cameras added</option> : null}
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.status})
              </option>
            ))}
          </Select>

          <Button
            onClick={handleToggleRun}
            disabled={!selected || busy}
            variant={selected?.status === "running" ? "danger" : "default"}
          >
            {selected?.status === "running" ? (
              <>
                <Square className="h-3.5 w-3.5" /> Stop
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" /> Start
              </>
            )}
          </Button>

          <Button variant="outline" onClick={handleReset} disabled={!selected}>
            <RotateCcw className="h-3.5 w-3.5" /> Reset Counters
          </Button>
        </div>
      </div>

      {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}

      <div className="grid gap-4 xl:grid-cols-4">
        <div className="space-y-3 xl:col-span-3">
          <Card>
            <CardHeader>
              <CardTitle>{selected ? selected.name : "No Camera Selected"}</CardTitle>
              <div className="flex items-center gap-2">
                {selected?.status === "running" ? (
                  <>
                    <Badge variant="healthy">STREAMING</Badge>
                    <Badge variant={wsLive ? "accent" : "warning"}>
                      {wsLive ? "WS LIVE" : "WS WAIT"}
                    </Badge>
                  </>
                ) : (
                  <Badge>{selected?.status ?? "IDLE"}</Badge>
                )}
              </div>
            </CardHeader>
            <CardContent>
              {selected?.status === "running" ? (
                <div className="overflow-hidden rounded-md border border-border-strong bg-black">
                  <img
                    src={apiUrl(`/api/cameras/${selected.id}/stream`)}
                    alt="Live processed feed"
                    className="aspect-video w-full object-contain"
                  />
                </div>
              ) : (
                <EmptyState
                  icon={Video}
                  title={selected ? "Camera is stopped" : "Add a camera to begin"}
                  description={
                    selected?.error_message ||
                    "Click Start above to open the real camera feed and begin YOLO detection and tracking."
                  }
                />
              )}
            </CardContent>
          </Card>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {[
              { label: "FPS", value: (telemetry?.fps ?? selected?.runtime_fps ?? 0).toFixed(1) },
              { label: "Inference", value: `${(telemetry?.inference_ms ?? selected?.inference_ms ?? 0).toFixed(1)} ms` },
              { label: "Active IDs", value: telemetry?.active_tracks ?? selected?.active_tracks ?? 0 },
              { label: "Entries / Exits", value: `${telemetry?.counts?.total_entry ?? 0} / ${telemetry?.counts?.total_exit ?? 0}` },
              { label: "Crowd Level", value: telemetry?.crowd?.density_level ?? "Low" },
            ].map((s) => (
              <Card key={s.label}>
                <CardContent className="p-3">
                  <p className="text-[11px] text-muted">{s.label}</p>
                  <p className="mt-1 font-mono text-lg font-semibold tabular-nums">{s.value}</p>
                </CardContent>
              </Card>
            ))}
          </div>

          {telemetry && !telemetry.is_calibrated ? (
            <div className="rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
              {telemetry.speed_status}
            </div>
          ) : null}
        </div>

        {/* Live pipeline controls */}
        <Card>
          <CardHeader>
            <CardTitle>Pipeline Controls</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {!selected ? (
              <p className="text-muted">Select a camera to configure live inference options.</p>
            ) : (
              <>
                <div className="space-y-1.5">
                  <div className="flex justify-between">
                    <label className="text-muted">Confidence Threshold</label>
                    <span className="font-mono">{selected.config.confidence.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min={0.05}
                    max={0.95}
                    step={0.05}
                    value={selected.config.confidence}
                    onChange={(e) => updateConfig({ confidence: Number(e.target.value) })}
                    className="w-full accent-sky-400"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-muted">Tracking Algorithm</label>
                  <Select
                    value={selected.config.tracker}
                    onChange={(e) => updateConfig({ tracker: e.target.value })}
                  >
                    <option value="bytetrack">ByteTrack</option>
                    <option value="botsort">BoT-SORT</option>
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-muted">Inference Image Size</label>
                  <Select
                    value={selected.config.imgsz}
                    onChange={(e) => updateConfig({ imgsz: Number(e.target.value) })}
                  >
                    <option value={320}>320 px (Fastest CPU)</option>
                    <option value={480}>480 px (Balanced)</option>
                    <option value={640}>640 px (Default)</option>
                    <option value={800}>800 px (Higher Detail)</option>
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <label className="text-muted">Frame Skip (1 = every frame)</label>
                  <Select
                    value={selected.config.frame_skip}
                    onChange={(e) => updateConfig({ frame_skip: Number(e.target.value) })}
                  >
                    {[1, 2, 3, 4, 5].map((n) => (
                      <option key={n} value={n}>
                        Every {n} frame{n > 1 ? "s" : ""}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="space-y-2 border-t border-border pt-3">
                  {(
                    [
                      { key: "show_trajectories", label: "Show Trajectories" },
                      { key: "show_heatmap", label: "Overlay Heatmap" },
                      { key: "blur_faces", label: "Privacy Face Blur (Haar)" },
                    ] as const
                  ).map((opt) => (
                    <label key={opt.key} className="flex items-center justify-between cursor-pointer">
                      <span className="text-foreground">{opt.label}</span>
                      <input
                        type="checkbox"
                        checked={Boolean(selected.config[opt.key])}
                        onChange={(e) => updateConfig({ [opt.key]: e.target.checked })}
                        className="h-4 w-4 accent-sky-400"
                      />
                    </label>
                  ))}
                </div>

                <div className="space-y-2 border-t border-border pt-3">
                  <div className="flex items-center justify-between">
                    <span className="text-muted">Class Filter (empty = all 15)</span>
                    {(selected.config.class_filter?.length ?? 0) > 0 ? (
                      <button
                        className="text-[11px] text-accent hover:underline"
                        onClick={() => updateConfig({ class_filter: [] })}
                      >
                        All
                      </button>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {SUPPORTED_CLASSES.map((cls) => {
                      const active = (selected.config.class_filter || []).includes(cls);
                      return (
                        <button
                          key={cls}
                          type="button"
                          onClick={() => toggleClass(cls)}
                          className={`rounded border px-2 py-0.5 text-[11px] transition-colors ${
                            active
                              ? "border-accent/50 bg-accent/20 text-sky-200"
                              : "border-border-strong bg-canvas text-muted hover:text-foreground"
                          }`}
                        >
                          {DISPLAY_CLASS_NAME[cls]}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
