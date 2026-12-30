import { useEffect, useState } from "react";
import { Save, Trash2 } from "lucide-react";
import { api } from "@/services/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorBanner,
  Input,
  Select,
} from "@/components/ui/primitives";

export function SettingsPage() {
  const [settings, setSettings] = useState<Record<string, any> | null>(null);
  const [tracker, setTracker] = useState("bytetrack");
  const [frameSkip, setFrameSkip] = useState("1");
  const [blurFaces, setBlurFaces] = useState(false);
  const [retentionDays, setRetentionDays] = useState("7");
  const [cleanupMsg, setCleanupMsg] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const s = await api.getSettings();
    setSettings(s);
    setTracker(s.default_tracker || "bytetrack");
    setFrameSkip(String(s.frame_skip || 1));
    setBlurFaces(Boolean(s.privacy_blur_faces));
    setRetentionDays(String(s.video_retention_days || 7));
  };

  useEffect(() => {
    load().catch((e) => setError((e as Error).message));
  }, []);

  const handleSave = async () => {
    setError(null);
    try {
      const updated = await api.updateSettings({
        default_tracker: tracker,
        frame_skip: Number(frameSkip),
        privacy_blur_faces: blurFaces,
        video_retention_days: Number(retentionDays),
      });
      setSettings(updated);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleCleanup = async () => {
    setError(null);
    try {
      const res = await api.runRetentionCleanup();
      setCleanupMsg(`Removed ${res.files_removed} expired file(s), freed ${res.mb_freed} MB (retention: ${res.retention_days} days).`);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-semibold tracking-tight">Settings & Privacy</h1>
        <p className="text-xs text-muted">
          Configure global pipeline defaults, privacy face blurring, retention policy, and inspect runtime health.
        </p>
      </div>

      {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}
      {cleanupMsg ? (
        <div className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
          {cleanupMsg}
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Pipeline & Privacy Defaults</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="space-y-1">
              <label className="text-muted">Default Tracker</label>
              <Select value={tracker} onChange={(e) => setTracker(e.target.value)}>
                <option value="bytetrack">ByteTrack</option>
                <option value="botsort">BoT-SORT</option>
              </Select>
            </div>
            <div className="space-y-1">
              <label className="text-muted">Default Frame Skip</label>
              <Input type="number" min="1" max="10" value={frameSkip} onChange={(e) => setFrameSkip(e.target.value)} />
            </div>
            <div className="space-y-1">
              <label className="text-muted">Video Retention (days)</label>
              <Input type="number" min="1" max="365" value={retentionDays} onChange={(e) => setRetentionDays(e.target.value)} />
            </div>
            <label className="flex items-center justify-between pt-2 cursor-pointer">
              <div>
                <p className="font-medium">Optional Face Blurring (Privacy)</p>
                <p className="text-[11px] text-muted">Best-effort frontal-face Gaussian blur via OpenCV Haar cascade (no identity recognition).</p>
              </div>
              <input type="checkbox" checked={blurFaces} onChange={(e) => setBlurFaces(e.target.checked)} className="h-4 w-4 accent-sky-400" />
            </label>
            <div className="flex gap-2 pt-2">
              <Button onClick={handleSave} className="flex-1">
                <Save className="h-3.5 w-3.5" /> {saved ? "Saved" : "Save Settings"}
              </Button>
              <Button variant="outline" onClick={handleCleanup}>
                <Trash2 className="h-3.5 w-3.5" /> Run Cleanup
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>System & Security Posture</CardTitle></CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-muted">Database Engine</span>
              <Badge variant="accent">{settings?.database_backend ?? "—"}</Badge>
            </div>
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-muted">Max Upload Size</span>
              <span className="font-mono">{settings?.max_upload_mb ?? 250} MB</span>
            </div>
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-muted">RTSP Credential Masking</span>
              <Badge variant="healthy">Enabled</Badge>
            </div>
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-muted">Facial Identity Recognition</span>
              <Badge>Disabled by policy</Badge>
            </div>
            <div className="rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-[11px] text-amber-200">
              Production note: V1 runs as a single-tenant local workstation platform without login/JWT authentication, TLS termination, or rate limiting. Add authentication, HTTPS, and load testing before exposing publicly.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
