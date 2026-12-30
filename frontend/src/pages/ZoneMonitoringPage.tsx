import { useEffect, useState } from "react";
import { MapPin, Plus, Trash2 } from "lucide-react";
import { api, apiUrl } from "@/services/api";
import {
  DISPLAY_CLASS_NAME,
  SUPPORTED_CLASSES,
  type Camera,
  type Zone,
} from "@/types/api";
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

export function ZoneMonitoringPage() {
  const [zones, setZones] = useState<Zone[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [cameraId, setCameraId] = useState<number | null>(null);
  const [zoneName, setZoneName] = useState("");
  const [zoneType, setZoneType] = useState<Zone["zone_type"]>("restricted");
  const [draftPts, setDraftPts] = useState<number[][]>([]);
  const [monitoredClasses, setMonitoredClasses] = useState<string[]>(["person", "car"]);
  const [invertDir, setInvertDir] = useState(false);
  const [allowedDirDeg, setAllowedDirDeg] = useState("0");
  const [angleTol, setAngleTol] = useState("60");
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const [zs, cams] = await Promise.all([api.listZones(), api.listCameras()]);
    setZones(zs);
    setCameras(cams);
    if (cams.length > 0 && cameraId === null) setCameraId(cams[0].id);
  };

  useEffect(() => {
    load().catch((e) => setError((e as Error).message));
  }, []);

  const selectedCam = cameras.find((c) => c.id === cameraId) ?? null;

  const toggleClass = (c: string) => {
    setMonitoredClasses((prev) =>
      prev.includes(c) ? prev.filter((x) => x !== c) : [...prev, c]
    );
  };

  const handleCreate = async () => {
    setError(null);
    if (!zoneName.trim()) {
      setError("Enter a zone or counting line name.");
      return;
    }
    if (zoneType === "counting_line" && draftPts.length !== 2) {
      setError("A counting line requires exactly 2 points.");
      return;
    }
    if (zoneType !== "counting_line" && draftPts.length < 3) {
      setError("A polygon zone requires at least 3 vertices.");
      return;
    }
    try {
      await api.createZone({
        camera_id: cameraId,
        zone_name: zoneName.trim(),
        polygon_coordinates: draftPts,
        coord_space: "normalized",
        zone_type: zoneType,
        config: {
          active: true,
          monitored_classes: monitoredClasses,
          invert_direction: invertDir,
          allowed_direction_deg: zoneType === "direction" ? Number(allowedDirDeg) : null,
          angle_tolerance_deg: Number(angleTol),
          low_max: 5,
          medium_max: 15,
          high_max: 30,
        },
      });
      setZoneName("");
      setDraftPts([]);
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.deleteZone(id);
      setZones((prev) => prev.filter((z) => z.id !== id));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const shapes = zones
    .filter((z) => cameraId === null || z.camera_id === null || z.camera_id === cameraId)
    .map((z) => ({
      id: z.id,
      label: z.zone_name,
      type: z.zone_type,
      points: z.polygon_coordinates,
    }));

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">Zone Monitoring & Counting Lines</h1>
        <p className="text-xs text-muted">
          Draw restricted intrusion polygons, directed counting lines, crowd zones, and wrong-direction rules.
        </p>
      </div>

      {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Interactive Zone Canvas</CardTitle>
            <Select
              className="w-48"
              value={cameraId ?? ""}
              onChange={(e) => setCameraId(e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">All cameras (global)</option>
              {cameras.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </CardHeader>
          <CardContent>
            <ZoneCanvasEditor
              backgroundUrl={selectedCam?.status === "running" ? apiUrl(`/api/cameras/${selectedCam.id}/stream`) : null}
              mode={zoneType}
              draftPoints={draftPts}
              onChangePoints={setDraftPts}
              existingShapes={shapes}
              aspectWidth={selectedCam?.width ?? 640}
              aspectHeight={selectedCam?.height ?? 360}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Create Zone / Line</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="space-y-1">
              <label className="text-muted">Name</label>
              <Input
                placeholder="e.g. Restricted Loading Bay"
                value={zoneName}
                onChange={(e) => setZoneName(e.target.value)}
              />
            </div>

            <div className="space-y-1">
              <label className="text-muted">Type</label>
              <Select
                value={zoneType}
                onChange={(e) => {
                  setZoneType(e.target.value as Zone["zone_type"]);
                  setDraftPts([]);
                }}
              >
                <option value="restricted">Restricted Intrusion Zone</option>
                <option value="counting_line">Virtual Counting Line (2 pts)</option>
                <option value="crowd">Crowd Monitoring Zone</option>
                <option value="direction">Wrong-Direction Zone</option>
              </Select>
            </div>

            {zoneType === "counting_line" ? (
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={invertDir}
                  onChange={(e) => setInvertDir(e.target.checked)}
                  className="accent-sky-400"
                />
                <span>Swap Entry / Exit direction</span>
              </label>
            ) : null}

            {zoneType === "direction" ? (
              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1">
                  <label className="text-muted">Allowed Angle (°)</label>
                  <Input type="number" min="0" max="360" value={allowedDirDeg} onChange={(e) => setAllowedDirDeg(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <label className="text-muted">Tolerance (±°)</label>
                  <Input type="number" min="15" max="170" value={angleTol} onChange={(e) => setAngleTol(e.target.value)} />
                </div>
              </div>
            ) : null}

            <div className="space-y-1.5">
              <span className="text-muted">Monitored Classes</span>
              <div className="flex flex-wrap gap-1.5">
                {SUPPORTED_CLASSES.slice(0, 8).map((cls) => (
                  <button
                    key={cls}
                    type="button"
                    onClick={() => toggleClass(cls)}
                    className={`rounded border px-2 py-0.5 text-[11px] ${
                      monitoredClasses.includes(cls)
                        ? "border-accent/50 bg-accent/20 text-sky-200"
                        : "border-border-strong bg-canvas text-muted"
                    }`}
                  >
                    {DISPLAY_CLASS_NAME[cls]}
                  </button>
                ))}
              </div>
            </div>

            <Button onClick={handleCreate} className="w-full">
              <Plus className="h-3.5 w-3.5" /> Save Zone
            </Button>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Configured Zones & Lines ({zones.length})</CardTitle>
        </CardHeader>
        <CardContent>
          {zones.length === 0 ? (
            <EmptyState
              icon={MapPin}
              title="No zones defined"
              description="Click points on the canvas above to add a restricted zone, crowd polygon, or counting line."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border text-[11px] uppercase text-muted">
                  <tr>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Vertices</th>
                    <th className="py-2 pr-3">Classes</th>
                    <th className="py-2 pr-3">Camera</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {zones.map((z) => (
                    <tr key={z.id}>
                      <td className="py-2 pr-3 font-medium">{z.zone_name}</td>
                      <td className="py-2 pr-3">
                        <Badge
                          variant={
                            z.zone_type === "restricted"
                              ? "danger"
                              : z.zone_type === "counting_line"
                              ? "accent"
                              : "warning"
                          }
                        >
                          {z.zone_type}
                        </Badge>
                      </td>
                      <td className="py-2 pr-3 font-mono">{z.polygon_coordinates.length}</td>
                      <td className="py-2 pr-3 text-muted">
                        {(z.config?.monitored_classes || []).join(", ") || "All"}
                      </td>
                      <td className="py-2 pr-3 text-muted">
                        {z.camera_id ? cameras.find((c) => c.id === z.camera_id)?.name ?? `#${z.camera_id}` : "Global"}
                      </td>
                      <td className="py-2 text-right">
                        <Button variant="ghost" size="icon" onClick={() => handleDelete(z.id)} aria-label="Delete zone">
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
