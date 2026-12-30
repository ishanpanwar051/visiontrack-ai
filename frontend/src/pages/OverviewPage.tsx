import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Camera,
  Car,
  Gauge,
  Layers,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, apiUrl, BackendUnavailableError, isBackendConfigured } from "@/services/api";
import { useWebSocket } from "@/hooks/useWebSocket";
import type { AlertItem, Camera as CameraType, OverviewAnalytics } from "@/types/api";
import { Badge, Card, CardContent, CardHeader, CardTitle, EmptyState } from "@/components/ui/primitives";
import { formatTime } from "@/lib/utils";

const CHART_COLORS = ["#38BDF8", "#34D399", "#F59E0B", "#A78BFA", "#F87171", "#60A5FA", "#94A3B8"];

export function OverviewPage() {
  const [data, setData] = useState<OverviewAnalytics | null>(null);
  const [cameras, setCameras] = useState<CameraType[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const isLocalHost =
    typeof window !== "undefined" &&
    (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");
  const previewOnly = !isBackendConfigured && !isLocalHost;

  const load = async () => {
    if (previewOnly) {
      setError(null);
      return;
    }
    try {
      const [ov, cams, al] = await Promise.all([
        api.overview(),
        api.listCameras(),
        api.listAlerts({ limit: 8 }),
      ]);
      setData(ov);
      setCameras(cams);
      setAlerts(al);
      setError(null);
    } catch (err) {
      if (err instanceof BackendUnavailableError) {
        setError(null);
      } else {
        setError((err as Error).message);
      }
    }
  };

  useEffect(() => {
    if (previewOnly) return;
    load();
    const timer = window.setInterval(load, 5000);
    return () => window.clearInterval(timer);
  }, [previewOnly]);

  useWebSocket<{ type: string; alert?: AlertItem }>("/ws/alerts", (msg) => {
    if (msg?.type === "alert" && msg.alert) {
      setAlerts((prev) => [msg.alert!, ...prev].slice(0, 8));
    }
  });

  const liveCam = cameras.find((c) => c.status === "running") ?? null;

  const kpis = [
    { label: "Total Objects Detected", value: data?.total_objects_detected ?? 0, icon: Layers },
    { label: "Active Tracking IDs", value: data?.active_tracking_ids ?? 0, icon: Activity },
    { label: "Total People", value: data?.total_people ?? 0, icon: Users },
    { label: "Total Vehicles", value: data?.total_vehicles ?? 0, icon: Car },
    { label: "Current FPS", value: (data?.current_fps ?? 0).toFixed(1), icon: Gauge },
    { label: "Active Cameras", value: `${data?.active_cameras ?? 0} / ${data?.total_cameras ?? 0}`, icon: Camera },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Overview Dashboard</h1>
          <p className="text-xs text-muted">
            Live metrics and aggregated analytics from persisted detection sessions.
          </p>
        </div>
        <Link
          to="/live"
          className="rounded-md bg-accent px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-300"
        >
          Open Live Monitoring
        </Link>
      </div>

      {previewOnly ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-accent/30 bg-accent/10 px-4 py-3 text-xs">
          <div className="space-y-0.5">
            <p className="font-semibold text-foreground">
              Hosted Frontend Preview — Inference Backend Not Connected
            </p>
            <p className="text-muted">
              No fake or simulated detections are displayed. Measured YOLO11n benchmarks (640×640):{" "}
              <span className="font-mono text-foreground">30.4 FPS (32.9 ms) GPU</span> ·{" "}
              <span className="font-mono text-foreground">17.3 FPS (57.9 ms) CPU</span>. Run the
              Docker/FastAPI backend and set <code className="font-mono">VITE_API_BASE_URL</code>{" "}
              for live video streams.
            </p>
          </div>
          <a
            href="https://github.com/ishanpanwar051/visiontrack-ai"
            target="_blank"
            rel="noreferrer"
            className="shrink-0 rounded-md border border-accent/40 bg-surface px-3 py-1.5 font-medium text-accent hover:bg-surface-raised"
          >
            View Setup on GitHub
          </a>
        </div>
      ) : error ? (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">
          {error}
        </div>
      ) : null}

      {/* Top 6 KPIs */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <Card key={k.label}>
              <CardContent className="p-3.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] text-muted">{k.label}</span>
                  <Icon className="h-3.5 w-3.5 text-slate-500" />
                </div>
                <p className="mt-2 font-mono text-2xl font-semibold tabular-nums">{k.value}</p>
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Main section: Live preview left, alerts + cameras + breakdown right */}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Live Video Monitoring</CardTitle>
            {liveCam ? (
              <Badge variant="healthy">{liveCam.name} • LIVE</Badge>
            ) : (
              <Badge>No active stream</Badge>
            )}
          </CardHeader>
          <CardContent>
            {liveCam ? (
              <div className="overflow-hidden rounded-md border border-border-strong bg-black">
                <img
                  src={apiUrl(`/api/cameras/${liveCam.id}/stream`)}
                  alt={liveCam.name}
                  className="aspect-video w-full object-contain"
                />
              </div>
            ) : (
              <EmptyState
                icon={Camera}
                title="No camera streaming right now"
                description="Add a webcam, USB camera, or RTSP stream in Camera Management, or analyze an uploaded MP4/AVI/MOV video."
                action={
                  <div className="flex gap-2">
                    <Link
                      to="/cameras"
                      className="rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-300"
                    >
                      Add Camera
                    </Link>
                    <Link
                      to="/videos"
                      className="rounded-md border border-border-strong px-3 py-1.5 text-xs text-foreground hover:bg-surface-raised"
                    >
                      Upload Video
                    </Link>
                  </div>
                }
              />
            )}
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Recent Alerts</CardTitle>
              <Link to="/alerts" className="text-[11px] text-accent hover:underline">
                View all
              </Link>
            </CardHeader>
            <CardContent className="space-y-2 max-h-56 overflow-y-auto">
              {alerts.length === 0 ? (
                <p className="py-4 text-center text-xs text-muted">No alerts recorded yet.</p>
              ) : (
                alerts.map((al) => (
                  <div
                    key={al.id}
                    className="rounded border border-border bg-canvas/60 px-2.5 py-2 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-foreground">{al.alert_type}</span>
                      <Badge
                        variant={
                          al.severity === "critical" || al.severity === "high"
                            ? "danger"
                            : al.severity === "medium"
                            ? "warning"
                            : "default"
                        }
                      >
                        {al.severity}
                      </Badge>
                    </div>
                    <p className="mt-1 text-[11px] text-muted line-clamp-2">{al.description}</p>
                    <p className="mt-1 font-mono text-[10px] text-slate-500">
                      {formatTime(al.created_at)}
                    </p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Active Cameras</CardTitle>
              <Link to="/cameras" className="text-[11px] text-accent hover:underline">
                Manage
              </Link>
            </CardHeader>
            <CardContent className="space-y-2">
              {cameras.length === 0 ? (
                <p className="py-3 text-center text-xs text-muted">No cameras configured.</p>
              ) : (
                cameras.map((cam) => (
                  <div
                    key={cam.id}
                    className="flex items-center justify-between rounded border border-border bg-canvas/60 px-2.5 py-1.5 text-xs"
                  >
                    <div>
                      <p className="font-medium">{cam.name}</p>
                      <p className="font-mono text-[10px] text-muted">
                        {cam.camera_type} • {cam.runtime_fps.toFixed(1)} FPS • {cam.active_tracks} IDs
                      </p>
                    </div>
                    <Badge variant={cam.status === "running" ? "healthy" : cam.status === "error" ? "danger" : "default"}>
                      {cam.status}
                    </Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Bottom analytics charts (strictly backend data) */}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Object Distribution</CardTitle>
          </CardHeader>
          <CardContent className="h-60">
            {!data || data.object_distribution.length === 0 ? (
              <EmptyState icon={Layers} title="No detections yet" description="Run live monitoring or video analysis to populate class counts." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={data.object_distribution}
                    dataKey="count"
                    nameKey="class_name"
                    innerRadius={45}
                    outerRadius={78}
                    paddingAngle={2}
                  >
                    {data.object_distribution.map((_, idx) => (
                      <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                </PieChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Hourly Activity</CardTitle>
          </CardHeader>
          <CardContent className="h-60">
            {!data || data.hourly_activity.length === 0 ? (
              <EmptyState icon={Activity} title="No hourly history" description="Activity buckets appear once detections are saved." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.hourly_activity}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2630" />
                  <XAxis dataKey="hour" stroke="#8B98A9" fontSize={10} />
                  <YAxis stroke="#8B98A9" fontSize={10} />
                  <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                  <Area type="monotone" dataKey="count" stroke="#38BDF8" fill="#38BDF8" fillOpacity={0.18} />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Entry vs. Exit</CardTitle>
          </CardHeader>
          <CardContent className="h-60">
            {!data || data.entry_vs_exit.length === 0 ? (
              <EmptyState icon={Car} title="No line crossings" description="Create a counting line in Zone Monitoring to track entry/exit flow." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.entry_vs_exit}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2630" />
                  <XAxis dataKey="label" stroke="#8B98A9" fontSize={10} />
                  <YAxis stroke="#8B98A9" fontSize={10} />
                  <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="entry" fill="#34D399" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="exit" fill="#F59E0B" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card className="md:col-span-1 xl:col-span-2">
          <CardHeader>
            <CardTitle>Crowd Density Timeline</CardTitle>
          </CardHeader>
          <CardContent className="h-56">
            {!data || data.crowd_density.length === 0 ? (
              <EmptyState icon={Users} title="No crowd samples" description="Person count samples record automatically during active sessions." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.crowd_density}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2630" />
                  <XAxis dataKey="timestamp" stroke="#8B98A9" fontSize={10} />
                  <YAxis stroke="#8B98A9" fontSize={10} />
                  <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                  <Line type="monotone" dataKey="person_count" stroke="#F59E0B" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Detection Performance</CardTitle>
          </CardHeader>
          <CardContent className="h-56">
            {!data || data.performance.length === 0 ? (
              <EmptyState icon={AlertTriangle} title="No session benchmarks" description="Measured FPS and latency appear after running a live or video session." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.performance}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2630" />
                  <XAxis dataKey="label" stroke="#8B98A9" fontSize={10} />
                  <YAxis stroke="#8B98A9" fontSize={10} />
                  <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="fps" name="FPS" fill="#38BDF8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="inference_ms" name="Latency (ms)" fill="#A78BFA" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
