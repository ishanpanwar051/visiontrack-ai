import { useEffect, useState } from "react";
import { Activity, Search } from "lucide-react";
import { api } from "@/services/api";
import { DISPLAY_CLASS_NAME, type Camera, type TrackItem, type VideoSession } from "@/types/api";
import {
  Badge,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Select,
} from "@/components/ui/primitives";
import { formatDuration, formatTime } from "@/lib/utils";

export function ObjectTrackingPage() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [videos, setVideos] = useState<VideoSession[]>([]);
  const [sourceMode, setSourceMode] = useState<"camera" | "video">("camera");
  const [selectedCamId, setSelectedCamId] = useState<number | null>(null);
  const [selectedSessionId, setSelectedSessionId] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [tracks, setTracks] = useState<TrackItem[]>([]);
  const [selectedTrack, setSelectedTrack] = useState<TrackItem | null>(null);
  const [dbHistory, setDbHistory] = useState<{ x: number; y: number; speed_kmh: number | null; direction: string | null; timestamp: string }[]>([]);

  useEffect(() => {
    Promise.all([api.listCameras(), api.listVideos()]).then(([cams, vids]) => {
      setCameras(cams);
      setVideos(vids);
      if (cams.length > 0) setSelectedCamId(cams[0].id);
      if (vids.length > 0) setSelectedSessionId(vids[0].id);
      if (cams.length === 0 && vids.length > 0) setSourceMode("video");
    });
  }, []);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      if (sourceMode === "camera" && selectedCamId !== null) {
        const res = await api.getCameraTracks(selectedCamId);
        if (alive) setTracks(res.tracks);
      } else if (sourceMode === "video" && selectedSessionId !== null) {
        const res = await api.sessionTracks(selectedSessionId, search.trim() || undefined);
        if (alive) setTracks(res.tracks);
      } else if (alive) {
        setTracks([]);
      }
    };
    load().catch(() => {});
    const timer = sourceMode === "camera" ? window.setInterval(() => load().catch(() => {}), 2000) : undefined;
    return () => {
      alive = false;
      if (timer) window.clearInterval(timer);
    };
  }, [sourceMode, selectedCamId, selectedSessionId, search]);

  const selectTrack = async (t: TrackItem) => {
    setSelectedTrack(t);
    if (sourceMode === "video" && selectedSessionId !== null) {
      try {
        const d = await api.trackDetail(selectedSessionId, t.track_id);
        setDbHistory(d.history);
      } catch {
        setDbHistory([]);
      }
    } else {
      setDbHistory([]);
    }
  };

  const filtered = tracks.filter((t) =>
    search.trim() ? String(t.track_id).includes(search.trim()) : true
  );

  const pathPts = selectedTrack?.history?.length
    ? selectedTrack.history
    : dbHistory.map((h) => [h.x, h.y]);

  const maxX = Math.max(640, ...pathPts.map((p) => p[0]));
  const maxY = Math.max(360, ...pathPts.map((p) => p[1]));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Object Tracking</h1>
          <p className="text-xs text-muted">
            Inspect active tracking IDs, trajectories, duration, movement direction, and history.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select className="w-36" value={sourceMode} onChange={(e) => setSourceMode(e.target.value as "camera" | "video")}>
            <option value="camera">Live Camera</option>
            <option value="video">Video Session</option>
          </Select>

          {sourceMode === "camera" ? (
            <Select className="w-48" value={selectedCamId ?? ""} onChange={(e) => setSelectedCamId(Number(e.target.value))}>
              {cameras.length === 0 ? <option value="">No cameras</option> : null}
              {cameras.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          ) : (
            <Select className="w-56" value={selectedSessionId ?? ""} onChange={(e) => setSelectedSessionId(Number(e.target.value))}>
              {videos.length === 0 ? <option value="">No video sessions</option> : null}
              {videos.map((v) => <option key={v.id} value={v.id}>#{v.id} {v.original_filename}</option>)}
            </Select>
          )}

          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
            <Input
              className="w-36 pl-8"
              placeholder="Search ID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Tracked Objects ({filtered.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {filtered.length === 0 ? (
              <EmptyState
                icon={Activity}
                title="No tracks available"
                description="Start a live camera or select a completed video analysis session to inspect tracked objects."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border text-[11px] uppercase text-muted">
                    <tr>
                      <th className="py-2 pr-3">ID</th>
                      <th className="py-2 pr-3">Class</th>
                      <th className="py-2 pr-3">Position</th>
                      <th className="py-2 pr-3">Duration</th>
                      <th className="py-2 pr-3">Direction</th>
                      <th className="py-2 pr-3">Speed</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border font-mono">
                    {filtered.map((t) => (
                      <tr
                        key={t.track_id}
                        onClick={() => selectTrack(t)}
                        className={`cursor-pointer hover:bg-surface-raised/70 ${
                          selectedTrack?.track_id === t.track_id ? "bg-accent/10" : ""
                        }`}
                      >
                        <td className="py-2 pr-3 text-accent">#{t.track_id}</td>
                        <td className="py-2 pr-3 font-sans">{DISPLAY_CLASS_NAME[t.class_name] ?? t.class_name}</td>
                        <td className="py-2 pr-3 text-muted">({Math.round(t.position[0])}, {Math.round(t.position[1])})</td>
                        <td className="py-2 pr-3">{formatDuration(t.duration_seconds)}</td>
                        <td className="py-2 pr-3">{t.direction}</td>
                        <td className="py-2 pr-3">{t.speed_kmh !== null ? `${t.speed_kmh.toFixed(1)} km/h` : "—"}</td>
                        <td className="py-2">
                          <Badge variant={t.active ? (t.is_stationary ? "warning" : "healthy") : "default"}>
                            {t.active ? (t.is_stationary ? "stationary" : "active") : "archived"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              {selectedTrack ? `Track #${selectedTrack.track_id} Trajectory` : "Trajectory Inspector"}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {!selectedTrack ? (
              <p className="text-muted">Select any tracking ID in the table to inspect its path and movement history.</p>
            ) : (
              <>
                <div className="overflow-hidden rounded border border-border-strong bg-canvas">
                  <svg viewBox={`0 0 ${maxX} ${maxY}`} className="aspect-video w-full">
                    {pathPts.length >= 2 ? (
                      <polyline
                        fill="none"
                        stroke="#38BDF8"
                        strokeWidth={3}
                        points={pathPts.map((p) => `${p[0]},${p[1]}`).join(" ")}
                      />
                    ) : null}
                    {pathPts.map((p, idx) => (
                      <circle
                        key={idx}
                        cx={p[0]}
                        cy={p[1]}
                        r={idx === pathPts.length - 1 ? 6 : 2.5}
                        fill={idx === pathPts.length - 1 ? "#34D399" : "#38BDF8"}
                      />
                    ))}
                  </svg>
                </div>
                <div className="grid grid-cols-2 gap-2 font-mono">
                  <div className="rounded border border-border bg-canvas/60 p-2">
                    <span className="text-[10px] text-muted">CLASS</span>
                    <p>{DISPLAY_CLASS_NAME[selectedTrack.class_name] ?? selectedTrack.class_name}</p>
                  </div>
                  <div className="rounded border border-border bg-canvas/60 p-2">
                    <span className="text-[10px] text-muted">DWELL</span>
                    <p>{formatDuration(selectedTrack.dwell_seconds)}</p>
                  </div>
                </div>
                {dbHistory.length > 0 ? (
                  <div className="max-h-48 overflow-y-auto space-y-1 font-mono text-[11px]">
                    {dbHistory.map((h, i) => (
                      <div key={i} className="flex justify-between rounded bg-canvas/50 px-2 py-1">
                        <span>({Math.round(h.x)}, {Math.round(h.y)}) {h.direction || ""}</span>
                        <span className="text-muted">{formatTime(h.timestamp)}</span>
                      </div>
                    ))}
                  </div>
                ) : null}
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
