import type {
  AlertItem,
  AvailableModel,
  Calibration,
  Camera,
  DetectionRow,
  HealthInfo,
  ModelInfo,
  OverviewAnalytics,
  ReportSummary,
  TrackItem,
  VideoSession,
  Zone,
} from "@/types/api";

const BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export const isBackendConfigured = Boolean(BASE);

export class BackendUnavailableError extends Error {
  constructor(
    message = "Hosted frontend preview — start the FastAPI + YOLO11 backend and set VITE_API_BASE_URL to enable live streams and analytics."
  ) {
    super(message);
    this.name = "BackendUnavailableError";
  }
}

export function apiUrl(path: string): string {
  return `${BASE}${path}`;
}

export function wsUrl(path: string): string {
  if (BASE.startsWith("http")) {
    return `${BASE.replace(/^http/, "ws")}${path}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}${path}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!isBackendConfigured && typeof window !== "undefined") {
    const isLocal =
      window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
    if (!isLocal) {
      throw new BackendUnavailableError();
    }
  }
  const headers = new Headers(init?.headers);
  if (init?.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(apiUrl(path), { ...init, headers });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || data.message || JSON.stringify(data);
    } catch {
      const text = await res.text();
      if (text) detail = text.slice(0, 200);
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    throw new BackendUnavailableError();
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthInfo>("/api/health"),

  // Cameras
  listCameras: () => request<Camera[]>("/api/cameras"),
  probeCameras: () => request<{ cameras: { index: number; width: number; height: number; available: boolean }[] }>("/api/cameras/probe"),
  createCamera: (payload: {
    name: string;
    source: string;
    camera_type: "webcam" | "usb" | "rtsp";
    width: number;
    height: number;
    fps: number;
    config?: Partial<Camera["config"]>;
  }) => request<Camera>("/api/cameras", { method: "POST", body: JSON.stringify(payload) }),
  updateCamera: (id: number, payload: Record<string, unknown>) =>
    request<Camera>(`/api/cameras/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteCamera: (id: number) => request<void>(`/api/cameras/${id}`, { method: "DELETE" }),
  startCamera: (id: number) => request<Camera>(`/api/cameras/${id}/start`, { method: "POST" }),
  stopCamera: (id: number) => request<Camera>(`/api/cameras/${id}/stop`, { method: "POST" }),
  resetCameraCounters: (id: number) => request<{ ok: boolean }>(`/api/cameras/${id}/counters/reset`, { method: "POST" }),
  getCameraTracks: (id: number) => request<{ camera_id: number; tracks: TrackItem[] }>(`/api/cameras/${id}/tracks`),
  getCalibration: (id: number) => request<Calibration>(`/api/cameras/${id}/calibration`),
  updateCalibration: (id: number, payload: Partial<Calibration>) =>
    request<Calibration>(`/api/cameras/${id}/calibration`, { method: "PUT", body: JSON.stringify(payload) }),

  // Zones
  listZones: (cameraId?: number) =>
    request<Zone[]>(cameraId !== undefined ? `/api/zones?camera_id=${cameraId}` : "/api/zones"),
  createZone: (payload: Omit<Zone, "id" | "created_at">) =>
    request<Zone>("/api/zones", { method: "POST", body: JSON.stringify(payload) }),
  updateZone: (id: number, payload: Partial<Zone>) =>
    request<Zone>(`/api/zones/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
  deleteZone: (id: number) => request<void>(`/api/zones/${id}`, { method: "DELETE" }),

  // Videos
  listVideos: () => request<VideoSession[]>("/api/videos"),
  videoStatus: (id: number) => request<VideoSession>(`/api/videos/${id}/status`),
  videoResults: (id: number) => request<VideoSession>(`/api/videos/${id}/results`),
  deleteVideo: (id: number) => request<void>(`/api/videos/${id}`, { method: "DELETE" }),
  uploadVideo: (
    file: File,
    onProgress?: (pct: number) => void,
    options?: { tracker?: string; confidence?: number; imgsz?: number; frame_skip?: number; blur_faces?: boolean }
  ) =>
    new Promise<VideoSession>((resolve, reject) => {
      const form = new FormData();
      form.append("file", file);
      if (options?.tracker) form.append("tracker", options.tracker);
      if (options?.confidence !== undefined) form.append("confidence", String(options.confidence));
      if (options?.imgsz !== undefined) form.append("imgsz", String(options.imgsz));
      if (options?.frame_skip !== undefined) form.append("frame_skip", String(options.frame_skip));
      if (options?.blur_faces !== undefined) form.append("blur_faces", String(options.blur_faces));
      const xhr = new XMLHttpRequest();
      xhr.open("POST", apiUrl("/api/videos/upload"));
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100));
      };
      xhr.onload = () => {
        try {
          const data = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300) resolve(data as VideoSession);
          else reject(new Error(data.detail || `Upload failed (${xhr.status})`));
        } catch {
          reject(new Error(`Upload failed (${xhr.status})`));
        }
      };
      xhr.onerror = () => reject(new Error("Network error during upload."));
      xhr.send(form);
    }),

  // Detections & tracking
  listDetections: (limit = 100, objectClass?: string) => {
    const q = new URLSearchParams({ limit: String(limit) });
    if (objectClass) q.set("object_class", objectClass);
    return request<DetectionRow[]>(`/api/detections?${q}`);
  },
  sessionDetections: (sessionId: number, limit = 200) =>
    request<DetectionRow[]>(`/api/detections/${sessionId}?limit=${limit}`),
  sessionTracks: (sessionId: number, search?: string) => {
    const q = search ? `?track_id=${encodeURIComponent(search)}` : "";
    return request<{ session_id: number; tracks: TrackItem[] }>(`/api/tracking/${sessionId}/tracks${q}`);
  },
  trackDetail: (sessionId: number, trackId: number) =>
    request<{ track_id: number; session_id: number; history: { x: number; y: number; speed_kmh: number | null; direction: string | null; timestamp: string }[] }>(
      `/api/tracking/${sessionId}/tracks/${trackId}`
    ),

  // Analytics
  overview: () => request<OverviewAnalytics>("/api/analytics/overview"),
  objectsAnalytics: () => request<{ by_class: { class_name: string; total: number; entry: number; exit: number }[] }>("/api/analytics/objects"),
  trafficAnalytics: () =>
    request<{
      vehicle_totals: Record<string, number>;
      entry_vs_exit: { class_name: string; entry: number; exit: number }[];
      overspeed_alerts: AlertItem[];
      calibration_summary: { camera_id: number; camera_name: string; is_calibrated: boolean; mode: string; speed_limit_kmh: number; message: string }[];
    }>("/api/analytics/traffic"),
  crowdAnalytics: () =>
    request<{
      current_person_count: number;
      density_level: string;
      peak_person_count: number;
      thresholds: { low_max: number; medium_max: number; high_max: number };
      zones: { camera_id: number; camera_name: string; zone_id: number; zone_name: string; person_count: number; level: string }[];
      history: { timestamp: string; person_count: number; level: string }[];
      note: string;
    }>("/api/analytics/crowd"),

  // Alerts
  listAlerts: (params?: { status?: string; severity?: string; alert_type?: string; search?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.severity) q.set("severity", params.severity);
    if (params?.alert_type) q.set("alert_type", params.alert_type);
    if (params?.search) q.set("search", params.search);
    if (params?.limit) q.set("limit", String(params.limit));
    return request<AlertItem[]>(`/api/alerts?${q}`);
  },
  updateAlert: (id: number, status: AlertItem["status"]) =>
    request<AlertItem>(`/api/alerts/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
  markAllAlertsRead: () => request<{ updated: number }>("/api/alerts/mark-all-read", { method: "POST" }),

  // Models & eval
  currentModel: () => request<ModelInfo>("/api/models/current"),
  availableModels: () => request<{ models: AvailableModel[] }>("/api/models/available"),
  switchModel: (weights_name: string, device?: string) =>
    request<ModelInfo>("/api/models/switch", { method: "POST", body: JSON.stringify({ weights_name, device }) }),
  updateModelConfig: (payload: { confidence_threshold?: number; image_size?: number; class_filter?: string[] }) =>
    request<ModelInfo>("/api/models/config", { method: "PATCH", body: JSON.stringify(payload) }),
  evaluationReports: () => request<{ reports: { filename: string; generated_at: string; title?: string; data: Record<string, any> }[] }>("/api/evaluation/reports"),
  runBenchmark: (frames = 15) =>
    request<Record<string, any>>(`/api/evaluation/benchmark?frames=${frames}`, { method: "POST" }),

  // Reports & settings
  reportSummary: (period: "daily" | "weekly" | "monthly") =>
    request<ReportSummary>(`/api/reports/summary?period=${period}`),
  getSettings: () => request<Record<string, any>>("/api/settings"),
  updateSettings: (payload: Record<string, any>) =>
    request<Record<string, any>>("/api/settings", { method: "PATCH", body: JSON.stringify(payload) }),
  runRetentionCleanup: () => request<{ files_removed: number; mb_freed: number; retention_days: number }>("/api/settings/retention/cleanup", { method: "POST" }),
};
