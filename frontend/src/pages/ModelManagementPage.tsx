import { useEffect, useState } from "react";
import { Cpu, Gauge, RefreshCw } from "lucide-react";
import { api } from "@/services/api";
import type { AvailableModel, ModelInfo } from "@/types/api";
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
} from "@/components/ui/primitives";

export function ModelManagementPage() {
  const [current, setCurrent] = useState<ModelInfo | null>(null);
  const [available, setAvailable] = useState<AvailableModel[]>([]);
  const [reports, setReports] = useState<{ filename: string; generated_at: string; title?: string; data: Record<string, any> }[]>([]);
  const [conf, setConf] = useState("0.35");
  const [imgsz, setImgsz] = useState("640");
  const [benchResult, setBenchResult] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      const [c, a, r] = await Promise.all([
        api.currentModel(),
        api.availableModels(),
        api.evaluationReports(),
      ]);
      setCurrent(c);
      setAvailable(a.models);
      setReports(r.reports);
      setConf(String(c.confidence_threshold));
      setImgsz(String(c.image_size));
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSaveConfig = async () => {
    setError(null);
    try {
      const updated = await api.updateModelConfig({
        confidence_threshold: Number(conf),
        image_size: Number(imgsz),
      });
      setCurrent(updated);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const handleSwitch = async (weightsName: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.switchModel(weightsName);
      setCurrent(updated);
      load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleBenchmark = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await api.runBenchmark(15);
      setBenchResult(res);
      load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold tracking-tight">Model Management & Evaluation</h1>
          <p className="text-xs text-muted">
            Inspect active pretrained YOLO weights, switch models, run real hardware benchmarks, and view saved evaluation reports.
          </p>
        </div>
        <Button onClick={handleBenchmark} disabled={busy}>
          <Gauge className="h-3.5 w-3.5" /> {busy ? "Running..." : "Run Hardware Benchmark"}
        </Button>
      </div>

      {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}

      {current ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Active Model</CardTitle>
              <Badge variant={current.loaded ? "healthy" : "danger"}>
                {current.loaded ? "LOADED" : "NOT LOADED"}
              </Badge>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
              <div><p className="text-muted">Model Name</p><p className="font-mono font-semibold">{current.model_name}</p></div>
              <div><p className="text-muted">Architecture</p><p className="font-mono font-semibold">{current.architecture}</p></div>
              <div><p className="text-muted">Runtime Version</p><p className="font-mono font-semibold">{current.version}</p></div>
              <div><p className="text-muted">Device</p><p className="font-mono font-semibold">{current.device}</p></div>
              <div className="sm:col-span-2"><p className="text-muted">Weights Path</p><p className="font-mono text-muted truncate">{current.weights_path}</p></div>
              <div className="col-span-full rounded border border-border bg-canvas/60 px-3 py-2 text-muted">
                {current.note}
              </div>
              {current.load_error ? (
                <div className="col-span-full rounded border border-red-500/30 bg-red-500/10 px-3 py-2 text-red-200">
                  {current.load_error}
                </div>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Global Inference Defaults</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="space-y-1">
                <label className="text-muted">Confidence Threshold</label>
                <Input type="number" min="0.05" max="0.95" step="0.05" value={conf} onChange={(e) => setConf(e.target.value)} />
              </div>
              <div className="space-y-1">
                <label className="text-muted">Image Size (px)</label>
                <Input type="number" min="160" max="1280" step="32" value={imgsz} onChange={(e) => setImgsz(e.target.value)} />
              </div>
              <Button onClick={handleSaveConfig} className="w-full">
                <RefreshCw className="h-3.5 w-3.5" /> Apply Defaults
              </Button>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {benchResult ? (
        <Card>
          <CardHeader><CardTitle>Latest Measured Hardware Benchmark</CardTitle></CardHeader>
          <CardContent className="grid grid-cols-2 gap-3 font-mono text-xs sm:grid-cols-5">
            <div><span className="text-muted">Device</span><p className="text-sm font-semibold">{benchResult.device}</p></div>
            <div><span className="text-muted">Mean Latency</span><p className="text-sm font-semibold">{benchResult.mean_inference_ms} ms</p></div>
            <div><span className="text-muted">P50</span><p className="text-sm font-semibold">{benchResult.p50_inference_ms} ms</p></div>
            <div><span className="text-muted">P95</span><p className="text-sm font-semibold">{benchResult.p95_inference_ms} ms</p></div>
            <div><span className="text-muted">Measured FPS</span><p className="text-sm font-semibold text-accent">{benchResult.measured_fps}</p></div>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader><CardTitle>Available Weights</CardTitle></CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-[11px] uppercase text-muted">
                <tr>
                  <th className="py-2 pr-3">Weights</th>
                  <th className="py-2 pr-3">Architecture</th>
                  <th className="py-2 pr-3">Recommended</th>
                  <th className="py-2 pr-3">Installed</th>
                  <th className="py-2 pr-3">Size</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {available.map((m) => (
                  <tr key={m.weights_name}>
                    <td className="py-2 pr-3 font-mono">{m.weights_name}</td>
                    <td className="py-2 pr-3">{m.architecture}</td>
                    <td className="py-2 pr-3 text-muted">{m.recommended_for}</td>
                    <td className="py-2 pr-3"><Badge variant={m.installed ? "healthy" : "default"}>{m.installed ? "Local" : "Download on use"}</Badge></td>
                    <td className="py-2 pr-3 font-mono">{m.size_mb ? `${m.size_mb} MB` : "—"}</td>
                    <td className="py-2 text-right">
                      {m.active ? (
                        <Badge variant="accent">Active</Badge>
                      ) : (
                        <Button size="sm" variant="outline" disabled={busy} onClick={() => handleSwitch(m.weights_name)}>
                          Switch
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Saved Evaluation & Benchmark Reports ({reports.length})</CardTitle></CardHeader>
        <CardContent className="space-y-3">
          {reports.length === 0 ? (
            <EmptyState
              icon={Cpu}
              title="No ground-truth evaluation reports yet"
              description="Run scripts/evaluate_detection.py or scripts/evaluate_tracking.py with a real YOLO/MOT dataset, or click Run Hardware Benchmark above."
            />
          ) : (
            reports.map((r) => (
              <details key={r.filename} className="rounded-md border border-border bg-canvas/50 px-3 py-2 text-xs">
                <summary className="cursor-pointer font-medium">
                  {r.title || r.filename} <span className="ml-2 font-mono text-[10px] text-muted">{r.generated_at}</span>
                </summary>
                <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-muted">
                  {JSON.stringify(r.data, null, 2)}
                </pre>
              </details>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
