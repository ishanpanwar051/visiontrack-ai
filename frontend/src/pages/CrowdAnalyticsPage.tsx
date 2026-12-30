import { useEffect, useState } from "react";
import { Save, Users } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, apiUrl } from "@/services/api";
import type { Camera } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Select,
} from "@/components/ui/primitives";

export function CrowdAnalyticsPage() {
  const [crowd, setCrowd] = useState<{
    current_person_count: number;
    density_level: string;
    peak_person_count: number;
    thresholds: { low_max: number; medium_max: number; high_max: number };
    zones: { camera_id: number; camera_name: string; zone_id: number; zone_name: string; person_count: number; level: string }[];
    history: { timestamp: string; person_count: number; level: string }[];
    note: string;
  } | null>(null);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [camId, setCamId] = useState<number | null>(null);
  const [lowMax, setLowMax] = useState("5");
  const [medMax, setMedMax] = useState("15");
  const [highMax, setHighMax] = useState("30");
  const [saved, setSaved] = useState(false);

  const load = async () => {
    const [cr, cams] = await Promise.all([api.crowdAnalytics(), api.listCameras()]);
    setCrowd(cr);
    setCameras(cams);
    setLowMax(String(cr.thresholds.low_max));
    setMedMax(String(cr.thresholds.medium_max));
    setHighMax(String(cr.thresholds.high_max));
    if (cams.length > 0 && camId === null) setCamId(cams[0].id);
  };

  useEffect(() => {
    load().catch(() => {});
    const t = window.setInterval(() => api.crowdAnalytics().then(setCrowd).catch(() => {}), 5000);
    return () => window.clearInterval(t);
  }, []);

  const saveThresholds = async () => {
    await api.updateSettings({
      crowd_low_max: Number(lowMax),
      crowd_medium_max: Number(medMax),
      crowd_high_max: Number(highMax),
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 2500);
    load();
  };

  const levelBadge = (lvl: string) =>
    lvl === "Critical" ? "danger" : lvl === "High" ? "warning" : lvl === "Medium" ? "accent" : "healthy";

  const activeCam = cameras.find((c) => c.id === camId && c.status === "running");

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">Crowd Analytics</h1>
        <p className="text-xs text-muted">
          People counting, zone-wise density classification, heatmaps, and peak-period tracking.
        </p>
      </div>

      {crowd?.note ? (
        <div className="rounded-md border border-border-strong bg-surface px-3 py-2 text-xs text-muted">
          {crowd.note}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Card><CardContent className="p-4"><p className="text-xs text-muted">Current People Count</p><p className="mt-1 font-mono text-3xl font-semibold">{crowd?.current_person_count ?? 0}</p></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-muted">Density Level</p><div className="mt-2"><Badge variant={levelBadge(crowd?.density_level ?? "Low")}>{crowd?.density_level ?? "Low"}</Badge></div></CardContent></Card>
        <Card><CardContent className="p-4"><p className="text-xs text-muted">Peak People Recorded</p><p className="mt-1 font-mono text-3xl font-semibold">{crowd?.peak_person_count ?? 0}</p></CardContent></Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Peak Period Timeline</CardTitle>
          </CardHeader>
          <CardContent className="h-64">
            {!crowd || crowd.history.length === 0 ? (
              <EmptyState icon={Users} title="No crowd history yet" description="Start a live camera stream or upload a video with people to track density over time." />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={crowd.history}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2630" />
                  <XAxis dataKey="timestamp" stroke="#8B98A9" fontSize={10} />
                  <YAxis stroke="#8B98A9" fontSize={10} />
                  <Tooltip contentStyle={{ background: "#11151B", border: "1px solid #2D3744", fontSize: 12 }} />
                  <Line type="monotone" dataKey="person_count" stroke="#38BDF8" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Density Thresholds</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="space-y-1">
              <label className="text-muted">Low max (≤ people)</label>
              <Input type="number" min="0" value={lowMax} onChange={(e) => setLowMax(e.target.value)} />
            </div>
            <div className="space-y-1">
              <label className="text-muted">Medium max (≤ people)</label>
              <Input type="number" min="1" value={medMax} onChange={(e) => setMedMax(e.target.value)} />
            </div>
            <div className="space-y-1">
              <label className="text-muted">High max (≤ people; above = Critical)</label>
              <Input type="number" min="2" value={highMax} onChange={(e) => setHighMax(e.target.value)} />
            </div>
            <Button onClick={saveThresholds} className="w-full">
              <Save className="h-3.5 w-3.5" /> {saved ? "Saved" : "Save Thresholds"}
            </Button>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Zone-wise Crowd Counts</CardTitle>
          </CardHeader>
          <CardContent>
            {!crowd || crowd.zones.length === 0 ? (
              <p className="py-6 text-center text-xs text-muted">
                No active crowd zones reported yet. Draw a Crowd zone in Zone Monitoring and run a camera.
              </p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase text-muted">
                  <tr>
                    <th className="py-2 pr-3">Camera</th>
                    <th className="py-2 pr-3">Zone</th>
                    <th className="py-2 pr-3">People</th>
                    <th className="py-2">Level</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border font-mono">
                  {crowd.zones.map((z) => (
                    <tr key={`${z.camera_id}-${z.zone_id}`}>
                      <td className="py-2 pr-3 font-sans">{z.camera_name}</td>
                      <td className="py-2 pr-3 font-sans">{z.zone_name}</td>
                      <td className="py-2 pr-3">{z.person_count}</td>
                      <td className="py-2"><Badge variant={levelBadge(z.level)}>{z.level}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Crowd Heatmap</CardTitle>
            <Select className="w-40" value={camId ?? ""} onChange={(e) => setCamId(Number(e.target.value))}>
              {cameras.length === 0 ? <option value="">No cameras</option> : null}
              {cameras.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </CardHeader>
          <CardContent>
            {activeCam ? (
              <img
                src={apiUrl(`/api/cameras/${activeCam.id}/heatmap?kind=crowd&t=${Date.now()}`)}
                alt="Crowd heatmap"
                className="aspect-video w-full rounded border border-border-strong object-contain bg-black"
                onError={(e) => {
                  (e.currentTarget as HTMLImageElement).style.display = "none";
                }}
              />
            ) : (
              <EmptyState icon={Users} title="Heatmap unavailable" description="Start a camera stream with people detected to generate a spatial crowd heatmap." />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
