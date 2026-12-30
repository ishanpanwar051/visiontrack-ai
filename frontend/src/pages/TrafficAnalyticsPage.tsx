import { useEffect, useState } from "react";
import { AlertTriangle, Car, Save } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, apiUrl } from "@/services/api";
import type { AlertItem, Calibration, Camera } from "@/types/api";
import { ZoneCanvasEditor } from "@/components/canvas/ZoneCanvasEditor";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorBanner,
  Input,
  Select,
} from "@/components/ui/primitives";
import { formatTime } from "@/lib/utils";

export function TrafficAnalyticsPage() {
  const [traffic, setTraffic] = useState<{
    vehicle_totals: Record<string, number>;
    entry_vs_exit: { class_name: string; entry: number; exit: number }[];
    overspeed_alerts: AlertItem[];
    calibration_summary: { camera_id: number; camera_name: string; is_calibrated: boolean; mode: string; speed_limit_kmh: number; message: string }[];
  } | null>(null);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [selectedCamId, setSelectedCamId] = useState<number | null>(null);
  const [cal, setCal] = useState<Calibration | null>(null);
  const [mode, setMode] = useState<"reference_line" | "homography" | "none">("reference_line");
  const [draftPts, setDraftPts] = useState<number[][]>([]);
  const [distanceMeters, setDistanceMeters] = useState("10");
  const [speedLimit, setSpeedLimit] = useState("60");
  const [worldWidth, setWorldWidth] = useState("10");
  const [worldLength, setWorldLength] = useState("20");
  const [error, setError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const load = async () => {
    const [tr, cams] = await Promise.all([api.trafficAnalytics(), api.listCameras()]);
    setTraffic(tr);
    setCameras(cams);
    if (cams.length > 0 && selectedCamId === null) setSelectedCamId(cams[0].id);
  };

  useEffect(() => {
    load().catch((e) => setError((e as Error).message));
  }, []);

  useEffect(() => {
    if (selectedCamId === null) return;
    api.getCalibration(selectedCamId).then((c) => {
      setCal(c);
      setMode(c.mode === "none" ? "reference_line" : c.mode);
      setDraftPts(c.reference_points || []);
      if (c.distance_meters) setDistanceMeters(String(c.distance_meters));
      setSpeedLimit(String(c.speed_limit_kmh || 60));
    });
  }, [selectedCamId]);

  const selectedCam = cameras.find((c) => c.id === selectedCamId) ?? null;

  const handleSaveCalibration = async () => {
    if (selectedCamId === null || !selectedCam) return;
    setError(null);
    setSavedMsg(null);
    try {
      // Convert normalized canvas points to pixel coordinates matching camera resolution
      const pxPts = draftPts.map((p) =>
        p[0] <= 1 && p[1] <= 1
          ? [Number((p[0] * selectedCam.width).toFixed(1)), Number((p[1] * selectedCam.height).toFixed(1))]
          : p
      );
      const payload: Partial<Calibration> = {
        mode,
        reference_points: mode === "none" ? [] : pxPts,
        distance_meters: mode === "reference_line" ? Number(distanceMeters) : null,
        world_points:
          mode === "homography"
            ? [
                [0, 0],
                [Number(worldWidth), 0],
                [Number(worldWidth), Number(worldLength)],
                [0, Number(worldLength)],
              ]
            : [],
        speed_limit_kmh: Number(speedLimit),
      };
      const updated = await api.updateCalibration(selectedCamId, payload);
      setCal(updated);
      setSavedMsg("Camera calibration saved.");
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const vehicleCards = ["car", "motorcycle", "bus", "truck", "bicycle"];

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">Traffic Analytics & Speed Calibration</h1>
        <p className="text-xs text-muted">
          Vehicle counts, entry/exit flow, and calibrated ground-plane speed estimation.
        </p>
      </div>

      {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}
      {savedMsg ? (
        <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
          {savedMsg}
        </div>
      ) : null}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {vehicleCards.map((vc) => (
          <Card key={vc}>
            <CardContent className="p-3">
              <p className="text-[11px] capitalize text-muted">{vc}</p>
              <p className="mt-1 font-mono text-2xl font-semibold tabular-nums">
                {traffic?.vehicle_totals?.[vc] ?? 0}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Entry vs. Exit by Class</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            {!traffic || traffic.entry_vs_exit.length === 0 ? (
              <EmptyState icon={Car} title="No crossing data yet" description="Add a counting line in Zone Monitoring and run a session." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={traffic.entry_vs_exit}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2630" />
                  <XAxis dataKey="class_name" stroke="#8B98A9" fontSize={11} />
                  <YAxis stroke="#8B98A9" fontSize={11} />
                  <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="entry" fill="#34D399" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="exit" fill="#F59E0B" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Overspeed Alerts</CardTitle>
          </CardHeader>
          <CardContent className="max-h-64 overflow-y-auto space-y-2">
            {!traffic || traffic.overspeed_alerts.length === 0 ? (
              <EmptyState icon={AlertTriangle} title="No overspeed alerts" description="Calibrate a camera below and set a speed limit to detect approximate overspeed events." />
            ) : (
              traffic.overspeed_alerts.map((al) => (
                <div key={al.id} className="rounded border border-border bg-canvas/60 px-3 py-2 text-xs">
                  <div className="flex justify-between">
                    <span className="font-medium">{al.description}</span>
                    <Badge variant="danger">{al.severity}</Badge>
                  </div>
                  <p className="mt-1 font-mono text-[10px] text-muted">{formatTime(al.created_at)}</p>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>

      {/* Camera Speed Calibration Panel */}
      <Card>
        <CardHeader>
          <CardTitle>Camera Calibration for Speed Estimation</CardTitle>
          <Badge variant={cal?.is_calibrated ? "healthy" : "warning"}>
            {cal?.is_calibrated ? "CALIBRATED" : "UNCALIBRATED"}
          </Badge>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            {cal?.message || "Speed estimation unavailable: Camera calibration required."}
          </div>

          {cameras.length === 0 ? (
            <p className="text-xs text-muted">Add a camera in Camera Management to configure speed calibration.</p>
          ) : (
            <div className="grid gap-4 lg:grid-cols-3">
              <div className="lg:col-span-2">
                <ZoneCanvasEditor
                  backgroundUrl={selectedCam?.status === "running" ? apiUrl(`/api/cameras/${selectedCam.id}/stream`) : null}
                  mode={mode === "homography" ? "calibration_4pt" : "calibration_2pt"}
                  draftPoints={draftPts}
                  onChangePoints={setDraftPts}
                  aspectWidth={selectedCam?.width ?? 640}
                  aspectHeight={selectedCam?.height ?? 360}
                />
              </div>

              <div className="space-y-3 text-xs">
                <div className="space-y-1">
                  <label className="text-muted">Camera</label>
                  <Select value={selectedCamId ?? ""} onChange={(e) => setSelectedCamId(Number(e.target.value))}>
                    {cameras.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </Select>
                </div>

                <div className="space-y-1">
                  <label className="text-muted">Calibration Mode</label>
                  <Select
                    value={mode}
                    onChange={(e) => {
                      setMode(e.target.value as "reference_line" | "homography" | "none");
                      setDraftPts([]);
                    }}
                  >
                    <option value="reference_line">2-Point Reference Distance</option>
                    <option value="homography">4-Point Planar Homography</option>
                    <option value="none">Disable Calibration</option>
                  </Select>
                </div>

                {mode === "reference_line" ? (
                  <div className="space-y-1">
                    <label className="text-muted">Known Reference Distance (meters)</label>
                    <Input type="number" min="0.5" step="0.5" value={distanceMeters} onChange={(e) => setDistanceMeters(e.target.value)} />
                  </div>
                ) : null}

                {mode === "homography" ? (
                  <div className="grid grid-cols-2 gap-2">
                    <div className="space-y-1">
                      <label className="text-muted">Road Width (m)</label>
                      <Input type="number" min="1" value={worldWidth} onChange={(e) => setWorldWidth(e.target.value)} />
                    </div>
                    <div className="space-y-1">
                      <label className="text-muted">Segment Length (m)</label>
                      <Input type="number" min="1" value={worldLength} onChange={(e) => setWorldLength(e.target.value)} />
                    </div>
                  </div>
                ) : null}

                <div className="space-y-1">
                  <label className="text-muted">Speed Limit Alert Threshold (km/h)</label>
                  <Input type="number" min="5" max="250" value={speedLimit} onChange={(e) => setSpeedLimit(e.target.value)} />
                </div>

                <Button onClick={handleSaveCalibration} className="w-full">
                  <Save className="h-3.5 w-3.5" /> Save Calibration
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
