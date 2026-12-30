import { useEffect, useState } from "react";
import { Camera as CameraIcon, Play, Plus, Search, Square, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import type { Camera } from "@/types/api";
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

export function CameraManagementPage() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [probed, setProbed] = useState<{ index: number; width: number; height: number }[]>([]);
  const [name, setName] = useState("");
  const [cameraType, setCameraType] = useState<"webcam" | "usb" | "rtsp">("webcam");
  const [source, setSource] = useState("0");
  const [width, setWidth] = useState("640");
  const [height, setHeight] = useState("360");
  const [fps, setFps] = useState("30");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      setCameras(await api.listCameras());
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleProbe = async () => {
    try {
      const res = await api.probeCameras();
      setProbed(res.cameras);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleAdd = async () => {
    setError(null);
    if (!name.trim()) {
      setError("Enter a camera name.");
      return;
    }
    try {
      const cam = await api.createCamera({
        name: name.trim(),
        source: source.trim(),
        camera_type: cameraType,
        width: Number(width),
        height: Number(height),
        fps: Number(fps),
      });
      setCameras((prev) => [...prev, cam]);
      setName("");
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleToggle = async (cam: Camera) => {
    setBusy(true);
    setError(null);
    try {
      const updated =
        cam.status === "running"
          ? await api.stopCamera(cam.id)
          : await api.startCamera(cam.id);
      setCameras((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: number) => {
    await api.deleteCamera(id);
    setCameras((prev) => prev.filter((c) => c.id !== id));
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Camera Management</h1>
          <p className="text-xs text-muted">
            Configure laptop webcams, USB cameras, and RTSP streams (RTSP credentials are masked in all responses and logs).
          </p>
        </div>
        <Button variant="outline" onClick={handleProbe}>
          <Search className="h-3.5 w-3.5" /> Probe Local Cameras
        </Button>
      </div>

      {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}

      {probed.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
          <span>Detected local cameras:</span>
          {probed.map((p) => (
            <button
              key={p.index}
              onClick={() => {
                setCameraType("webcam");
                setSource(String(p.index));
                setName(`Local Camera ${p.index}`);
              }}
              className="rounded border border-emerald-400/40 bg-black/30 px-2 py-0.5 font-mono hover:bg-emerald-500/20"
            >
              Index {p.index} ({p.width}×{p.height})
            </button>
          ))}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Add Camera</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 text-xs sm:grid-cols-6">
          <Input className="sm:col-span-2" placeholder="Camera name" value={name} onChange={(e) => setName(e.target.value)} />
          <Select value={cameraType} onChange={(e) => {
            const t = e.target.value as "webcam" | "usb" | "rtsp";
            setCameraType(t);
            setSource(t === "rtsp" ? "rtsp://" : t === "usb" ? "1" : "0");
          }}>
            <option value="webcam">Webcam</option>
            <option value="usb">USB Camera</option>
            <option value="rtsp">RTSP Stream</option>
          </Select>
          <Input
            className="sm:col-span-2"
            placeholder={cameraType === "rtsp" ? "rtsp://user:pass@host/stream" : "Device index (0, 1...)"}
            value={source}
            onChange={(e) => setSource(e.target.value)}
          />
          <Button onClick={handleAdd}>
            <Plus className="h-3.5 w-3.5" /> Add
          </Button>
          <div className="flex items-center gap-2 sm:col-span-6">
            <span className="text-muted">Resolution:</span>
            <Input className="w-24" type="number" value={width} onChange={(e) => setWidth(e.target.value)} />
            <span>×</span>
            <Input className="w-24" type="number" value={height} onChange={(e) => setHeight(e.target.value)} />
            <span className="ml-3 text-muted">Target FPS:</span>
            <Input className="w-20" type="number" value={fps} onChange={(e) => setFps(e.target.value)} />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Configured Cameras ({cameras.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {cameras.length === 0 ? (
            <EmptyState
              icon={CameraIcon}
              title="No cameras added"
              description="Click Probe Local Cameras to discover your webcam, or add an RTSP stream above."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase text-muted">
                  <tr>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Source</th>
                    <th className="py-2 pr-3">Config</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {cameras.map((cam) => (
                    <tr key={cam.id}>
                      <td className="py-2.5 pr-3 font-medium">{cam.name}</td>
                      <td className="py-2.5 pr-3 font-mono">{cam.camera_type}</td>
                      <td className="py-2.5 pr-3 font-mono text-muted">{cam.source}</td>
                      <td className="py-2.5 pr-3 font-mono text-muted">
                        {cam.width}×{cam.height} @ {cam.fps}fps
                      </td>
                      <td className="py-2.5 pr-3">
                        <Badge variant={cam.status === "running" ? "healthy" : cam.status === "error" ? "danger" : "default"}>
                          {cam.status}
                        </Badge>
                        {cam.error_message ? (
                          <p className="mt-1 text-[10px] text-red-300">{cam.error_message}</p>
                        ) : null}
                      </td>
                      <td className="py-2.5 text-right space-x-1">
                        <Button
                          size="sm"
                          variant={cam.status === "running" ? "danger" : "healthy"}
                          disabled={busy}
                          onClick={() => handleToggle(cam)}
                        >
                          {cam.status === "running" ? <><Square className="h-3 w-3" /> Stop</> : <><Play className="h-3 w-3" /> Start</>}
                        </Button>
                        <Button size="icon" variant="ghost" onClick={() => handleDelete(cam.id)} aria-label="Remove camera">
                          <Trash2 className="h-3.5 w-3.5 text-red-400" />
                        </Button>
                      </td>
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
