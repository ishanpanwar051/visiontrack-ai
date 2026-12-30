export const SUPPORTED_CLASSES = [
  "person",
  "car",
  "motorcycle",
  "bicycle",
  "bus",
  "truck",
  "train",
  "traffic light",
  "dog",
  "cat",
  "chair",
  "backpack",
  "handbag",
  "bottle",
  "laptop",
  "cell phone",
] as const;

export const DISPLAY_CLASS_NAME: Record<string, string> = {
  person: "Person",
  car: "Car",
  motorcycle: "Motorcycle",
  bicycle: "Bicycle",
  bus: "Bus",
  truck: "Truck",
  train: "Train",
  "traffic light": "Traffic light",
  dog: "Dog",
  cat: "Cat",
  chair: "Chair",
  backpack: "Backpack",
  handbag: "Handbag",
  bottle: "Bottle",
  laptop: "Laptop",
  "cell phone": "Mobile phone",
};

export interface CameraConfig {
  confidence: number;
  imgsz: number;
  tracker: "bytetrack" | "botsort";
  frame_skip: number;
  class_filter: string[];
  blur_faces: boolean;
  show_trajectories: boolean;
  show_heatmap: boolean;
}

export interface Camera {
  id: number;
  name: string;
  source: string;
  camera_type: "webcam" | "usb" | "rtsp";
  status: string;
  width: number;
  height: number;
  fps: number;
  config: CameraConfig;
  created_at: string;
  updated_at: string;
  runtime_fps: number;
  inference_ms: number;
  active_tracks: number;
  error_message: string | null;
}

export interface Calibration {
  camera_id: number;
  mode: "none" | "reference_line" | "homography";
  is_calibrated: boolean;
  reference_points: number[][];
  distance_meters: number | null;
  world_points: number[][];
  homography_matrix: number[][] | null;
  meters_per_pixel: number | null;
  speed_limit_kmh: number;
  notes: string;
  message: string;
}

export interface ZoneConfig {
  active: boolean;
  monitored_classes: string[];
  invert_direction: boolean;
  allowed_direction_deg: number | null;
  angle_tolerance_deg: number;
  low_max: number;
  medium_max: number;
  high_max: number;
}

export interface Zone {
  id: number;
  camera_id: number | null;
  zone_name: string;
  polygon_coordinates: number[][];
  coord_space: "normalized" | "pixel";
  zone_type: "restricted" | "counting_line" | "crowd" | "direction";
  config: ZoneConfig;
  created_at: string;
}

export interface AlertItem {
  id: number;
  alert_type: string;
  severity: "low" | "medium" | "high" | "critical";
  description: string;
  camera_id: number | null;
  session_id: number | null;
  tracking_id: number | null;
  status: "unread" | "read" | "resolved";
  created_at: string;
  resolved_at: string | null;
}

export interface VideoSession {
  id: number;
  camera_id: number | null;
  source_type: string;
  original_filename: string | null;
  file_size_bytes: number | null;
  status: string;
  progress_pct: number;
  processed_frames: number;
  total_frames: number;
  fps_measured: number | null;
  avg_inference_ms: number | null;
  summary: Record<string, any>;
  error_message: string | null;
  start_time: string;
  end_time: string | null;
  has_annotated_video: boolean;
}

export interface TrackItem {
  track_id: number;
  class_name: string;
  class_id: number;
  bbox: number[];
  position: number[];
  confidence: number;
  duration_seconds: number;
  dwell_seconds: number;
  direction: string;
  direction_deg: number | null;
  speed_kmh: number | null;
  is_stationary: boolean;
  active: boolean;
  lost_frames: number;
  first_seen_ts: number;
  last_seen_ts: number;
  history?: number[][];
}

export interface DetectionRow {
  id: number;
  session_id: number;
  tracking_id: number | null;
  object_class: string;
  confidence: number;
  bounding_box: number[];
  timestamp: string;
}

export interface ModelInfo {
  model_name: string;
  architecture: string;
  version: string;
  weights_path: string;
  loaded: boolean;
  load_error: string | null;
  device: string;
  confidence_threshold: number;
  image_size: number;
  supported_classes: string[];
  class_filter: string[];
  trained_or_finetuned: boolean;
  note: string;
}

export interface AvailableModel {
  weights_name: string;
  architecture: string;
  recommended_for: string;
  installed: boolean;
  size_mb: number | null;
  active: boolean;
  weights_path: string;
}

export interface OverviewAnalytics {
  total_objects_detected: number;
  active_tracking_ids: number;
  total_people: number;
  total_vehicles: number;
  current_fps: number;
  active_cameras: number;
  total_cameras: number;
  unread_alerts: number;
  object_distribution: { class_name: string; count: number }[];
  hourly_activity: { hour: string; count: number }[];
  entry_vs_exit: { label: string; entry: number; exit: number }[];
  crowd_density: { timestamp: string; person_count: number; level: string }[];
  performance: { label: string; fps: number; inference_ms: number }[];
}

export interface ReportSummary {
  period: string;
  from_timestamp: string;
  to_timestamp: string;
  sessions_count: number;
  total_objects: number;
  total_people: number;
  total_vehicles: number;
  total_entry: number;
  total_exit: number;
  by_class: Record<string, { total: number; entry: number; exit: number }>;
  total_alerts: number;
  alerts_by_type: Record<string, number>;
  crowd_samples: Record<string, number>;
  cameras_total: number;
  cameras_running: number;
  live_session_uptime_hours: number;
  note: string;
}

export interface HealthInfo {
  status: string;
  database: string;
  device: string;
  model_loaded: boolean;
  model_name: string;
  model_error: string | null;
}
