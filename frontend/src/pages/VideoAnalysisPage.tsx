import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, Film, Trash2, UploadCloud } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, apiUrl } from "@/services/api";
import type { VideoSession } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorBanner,
  ProgressBar,
  Select,
} from "@/components/ui/primitives";
import { formatBytes, formatTime } from "@/lib/utils";

export function VideoAnalysisPage() {
  const [videos, setVideos] = useState<VideoSession[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [tracker, setTracker] = useState("bytetrack");
  const [confidence, setConfidence] = useState("0.25");
  const [imgsz, setImgsz] = useState("960");
  const [frameSkip, setFrameSkip] = useState("1");
  const [blurFaces, setBlurFaces] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const list = await api.listVideos();
      setVideos(list);
      if (selectedId === null && list.length > 0) setSelectedId(list[0].id);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    load();
    const timer = window.setInterval(() => {
      api.listVideos().then(setVideos).catch(() => {});
    }, 2500);
    return () => window.clearInterval(timer);
  }, []);

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setError(null);
    const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
    if (!["mp4", "avi", "mov"].includes(ext)) {
      setError(`Unsupported file type '.${ext}'. Upload MP4, AVI, or MOV.`);
      return;
    }
    setUploadPct(0);
    try {
      const session = await api.uploadVideo(file, setUploadPct, {
        tracker,
        confidence: Number(confidence),
        imgsz: Number(imgsz),
        frame_skip: Number(frameSkip),
        blur_faces: blurFaces,
      });
      setVideos((prev) => [session, ...prev]);
      setSelectedId(session.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploadPct(null);
    }
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    handleFile(e.dataTransfer.files?.[0]);
  };

  const selected = videos.find((v) => v.id === selectedId) ?? null;
  const distData = Object.entries(selected?.summary?.counts?.by_class ?? {}).map(
    ([class_name, count]) => ({ class_name, count: Number(count) })
  );

  const handleDelete = async (id: number) => {
    await api.deleteVideo(id);
    setVideos((prev) => prev.filter((v) => v.id !== id));
    if (selectedId === id) setSelectedId(null);
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">Video Analysis</h1>
        <p className="text-xs text-muted">
          Upload MP4, AVI, or MOV videos for asynchronous YOLO detection, tracking, analytics, and annotated H.264 output.
        </p>
      </div>

      {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}

      <Card>
        <CardContent className="p-5 space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={onDrop}
            className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors ${
              dragOver ? "border-accent bg-accent/10" : "border-border-strong bg-canvas/50"
            }`}
          >
            <UploadCloud className="mb-2 h-8 w-8 text-slate-500" />
            <p className="text-sm font-medium">Drag and drop a video here</p>
            <p className="mt-1 text-xs text-muted">MP4, AVI, or MOV • asynchronous background processing</p>
            <label className="mt-3 cursor-pointer rounded-md bg-accent px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-300">
              Select Video File
              <input
                type="file"
                accept=".mp4,.avi,.mov"
                className="hidden"
                onChange={(e) => handleFile(e.target.files?.[0])}
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
            <div className="space-y-1">
              <label className="text-muted">Tracker</label>
              <Select value={tracker} onChange={(e) => setTracker(e.target.value)}>
                <option value="bytetrack">ByteTrack</option>
                <option value="botsort">BoT-SORT</option>
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-muted">Confidence</label>
              <Select value={confidence} onChange={(e) => setConfidence(e.target.value)}>
                <option value="0.15">0.15 (High recall)</option>
                <option value="0.25">0.25 (Balanced)</option>
                <option value="0.35">0.35</option>
                <option value="0.5">0.50</option>
                <option value="0.65">0.65</option>
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-muted">Image Size</label>
              <Select value={imgsz} onChange={(e) => setImgsz(e.target.value)}>
                <option value="640">640 px (Faster)</option>
                <option value="960">960 px (Small objects)</option>
                <option value="1280">1280 px (Max detail)</option>
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-muted">Frame Skip</label>
              <Select value={frameSkip} onChange={(e) => setFrameSkip(e.target.value)}>
                <option value="1">Every frame</option>
                <option value="2">Every 2 frames</option>
                <option value="3">Every 3 frames</option>
              </Select>
            </div>
            <label className="flex items-end gap-2 pb-2 cursor-pointer">
              <input
                type="checkbox"
                checked={blurFaces}
                onChange={(e) => setBlurFaces(e.target.checked)}
                className="accent-sky-400"
              />
              <span>Privacy Face Blur</span>
            </label>
          </div>

          {uploadPct !== null ? (
            <div className="space-y-1 text-xs">
              <div className="flex justify-between">
                <span>Uploading...</span>
                <span className="font-mono">{uploadPct}%</span>
              </div>
              <ProgressBar value={uploadPct} />
            </div>
          ) : null}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Analysis Queue ({videos.length})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 max-h-[520px] overflow-y-auto">
            {videos.length === 0 ? (
              <EmptyState icon={Film} title="No videos uploaded" description="Upload a clip above to generate detections, tracks, and annotated video." />
            ) : (
              videos.map((v) => (
                <div
                  key={v.id}
                  onClick={() => setSelectedId(v.id)}
                  className={`cursor-pointer rounded-md border p-3 text-xs transition-colors ${
                    selectedId === v.id
                      ? "border-accent/50 bg-accent/10"
                      : "border-border bg-canvas/50 hover:bg-surface-raised"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-medium truncate">{v.original_filename}</span>
                    <Badge
                      variant={
                        v.status === "completed"
                          ? "healthy"
                          : v.status === "failed"
                          ? "danger"
                          : "accent"
                      }
                    >
                      {v.status}
                    </Badge>
                  </div>
                  <p className="mt-1 font-mono text-[10px] text-muted">
                    {formatBytes(v.file_size_bytes)} • {formatTime(v.start_time)}
                  </p>
                  {v.status === "processing" || v.status === "queued" ? (
                    <div className="mt-2 space-y-1">
                      <ProgressBar value={v.progress_pct} />
                      <p className="font-mono text-[10px] text-muted">
                        {v.processed_frames} / {v.total_frames || "?"} frames ({v.progress_pct.toFixed(0)}%)
                      </p>
                    </div>
                  ) : null}
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>{selected ? selected.original_filename : "Analysis Details"}</CardTitle>
            {selected ? (
              <div className="flex items-center gap-2">
                {selected.has_annotated_video ? (
                  <a
                    href={apiUrl(`/api/videos/${selected.id}/download`)}
                    className="inline-flex items-center gap-1.5 rounded-md bg-accent px-2.5 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-300"
                  >
                    <Download className="h-3.5 w-3.5" /> MP4
                  </a>
                ) : null}
                <a
                  href={apiUrl(`/api/videos/${selected.id}/export/csv`)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-border-strong px-2.5 py-1.5 text-xs hover:bg-surface-raised"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" /> CSV
                </a>
                <Button variant="ghost" size="icon" onClick={() => handleDelete(selected.id)} aria-label="Delete video">
                  <Trash2 className="h-3.5 w-3.5 text-red-400" />
                </Button>
              </div>
            ) : null}
          </CardHeader>
          <CardContent className="space-y-4">
            {!selected ? (
              <p className="py-12 text-center text-xs text-muted">Select a video session on the left.</p>
            ) : selected.status === "failed" ? (
              <ErrorBanner message={selected.error_message || "Video processing failed."} />
            ) : (
              <>
                {selected.has_annotated_video ? (
                  <video
                    controls
                    src={apiUrl(`/api/videos/${selected.id}/download`)}
                    className="aspect-video w-full rounded-md border border-border-strong bg-black"
                  />
                ) : null}

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded border border-border bg-canvas/60 p-3">
                    <p className="text-[11px] text-muted">Total Objects</p>
                    <p className="font-mono text-xl font-semibold">{selected.summary?.counts?.total_objects ?? 0}</p>
                  </div>
                  <div className="rounded border border-border bg-canvas/60 p-3">
                    <p className="text-[11px] text-muted">People</p>
                    <p className="font-mono text-xl font-semibold">{selected.summary?.counts?.person_count ?? 0}</p>
                  </div>
                  <div className="rounded border border-border bg-canvas/60 p-3">
                    <p className="text-[11px] text-muted">Vehicles</p>
                    <p className="font-mono text-xl font-semibold">{selected.summary?.counts?.vehicle_count ?? 0}</p>
                  </div>
                  <div className="rounded border border-border bg-canvas/60 p-3">
                    <p className="text-[11px] text-muted">Avg FPS / Latency</p>
                    <p className="font-mono text-sm font-semibold">
                      {selected.fps_measured?.toFixed(1) ?? "—"} / {selected.avg_inference_ms?.toFixed(1) ?? "—"} ms
                    </p>
                  </div>
                </div>

                {distData.length > 0 ? (
                  <div className="h-52">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={distData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1F2630" />
                        <XAxis dataKey="class_name" stroke="#8B98A9" fontSize={11} />
                        <YAxis stroke="#8B98A9" fontSize={11} />
                        <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                        <Bar dataKey="count" fill="#38BDF8" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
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
