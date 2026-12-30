import { useEffect, useState } from "react";
import { RefreshCw, ScanSearch } from "lucide-react";
import { api } from "@/services/api";
import { DISPLAY_CLASS_NAME, SUPPORTED_CLASSES, type DetectionRow, type ModelInfo } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Select,
} from "@/components/ui/primitives";
import { formatTime } from "@/lib/utils";

export function ObjectDetectionPage() {
  const [detections, setDetections] = useState<DetectionRow[]>([]);
  const [model, setModel] = useState<ModelInfo | null>(null);
  const [classFilter, setClassFilter] = useState("");
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [det, mod] = await Promise.all([
        api.listDetections(150, classFilter || undefined),
        api.currentModel(),
      ]);
      setDetections(det);
      setModel(mod);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [classFilter]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Object Detection</h1>
          <p className="text-xs text-muted">
            Persisted YOLO detection events across live streams and uploaded videos.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select className="w-44" value={classFilter} onChange={(e) => setClassFilter(e.target.value)}>
            <option value="">All 15 classes</option>
            {SUPPORTED_CLASSES.map((c) => (
              <option key={c} value={c}>
                {DISPLAY_CLASS_NAME[c]}
              </option>
            ))}
          </Select>
          <Button variant="outline" onClick={load} disabled={loading}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
        </div>
      </div>

      {model ? (
        <div className="grid gap-3 sm:grid-cols-4">
          <Card><CardContent className="p-3"><p className="text-[11px] text-muted">Model</p><p className="font-mono text-sm font-semibold">{model.model_name}</p></CardContent></Card>
          <Card><CardContent className="p-3"><p className="text-[11px] text-muted">Device</p><p className="font-mono text-sm font-semibold">{model.device}</p></CardContent></Card>
          <Card><CardContent className="p-3"><p className="text-[11px] text-muted">Confidence Threshold</p><p className="font-mono text-sm font-semibold">{model.confidence_threshold.toFixed(2)}</p></CardContent></Card>
          <Card><CardContent className="p-3"><p className="text-[11px] text-muted">Input Resolution</p><p className="font-mono text-sm font-semibold">{model.image_size} px</p></CardContent></Card>
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Recent Detections ({detections.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {detections.length === 0 ? (
            <EmptyState
              icon={ScanSearch}
              title="No detections logged yet"
              description="Start a live camera or analyze an uploaded video to inspect actual bounding boxes, classes, and confidence scores."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase text-muted">
                  <tr>
                    <th className="py-2 pr-3">Session</th>
                    <th className="py-2 pr-3">Track ID</th>
                    <th className="py-2 pr-3">Class</th>
                    <th className="py-2 pr-3">Confidence</th>
                    <th className="py-2 pr-3">Bounding Box [x1,y1,x2,y2]</th>
                    <th className="py-2">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border font-mono">
                  {detections.map((d) => (
                    <tr key={d.id} className="hover:bg-surface-raised/60">
                      <td className="py-2 pr-3">#{d.session_id}</td>
                      <td className="py-2 pr-3">{d.tracking_id !== null ? `#${d.tracking_id}` : "—"}</td>
                      <td className="py-2 pr-3 font-sans">
                        <Badge variant="accent">{DISPLAY_CLASS_NAME[d.object_class] ?? d.object_class}</Badge>
                      </td>
                      <td className="py-2 pr-3 tabular-nums">{(d.confidence * 100).toFixed(1)}%</td>
                      <td className="py-2 pr-3 text-muted">[{d.bounding_box.map((v) => Math.round(v)).join(", ")}]</td>
                      <td className="py-2 text-muted">{formatTime(d.timestamp)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
