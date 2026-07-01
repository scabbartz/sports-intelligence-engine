// API types mirroring the SIE backend models

export interface Athlete {
  athlete_id: string;
  first_name: string;
  last_name: string;
  date_of_birth: string | null;
  gender: string | null;
  sport: string | null;
  created_at: string;
  updated_at: string | null;
}

export interface Assessment {
  assessment_id: string;
  assessment_name: string;
  description: string;
  minimum_cameras: number;
  is_active: boolean;
  created_at: string;
}

export interface Camera {
  camera_id: string;
  session_id: string;
  camera_name: string;
  position: string;
  serial_number: string | null;
  resolution: string;
  fps: number;
  created_at: string;
  connection_status: string;
  is_remote: boolean;
  has_intrinsics: boolean;
  expires_at: string | null;
}

export interface CameraConnection {
  camera_id: string;
  position: string;
  join_url: string;
  expires_at: string;
}

export interface Metric {
  metric_id: string;
  metric_name: string;
  metric_value: number | null;
  unit: string;
  status: string | null;
  frame_start: number | null;
  frame_end: number | null;
}

export interface Score {
  score_id: string;
  score_name: string;
  score_value: number | null;
  status: string | null;
}

export interface Session {
  session_id: string;
  athlete_id: string;
  athlete_name: string | null;
  assessment_type: string;
  assessment_name: string | null;
  assessment_date: string;
  operator_id: string | null;
  status: string;
  calibration_status: string | null;
  processing_status: string | null;
  created_at: string;
  updated_at: string;
  cameras?: Camera[];
  metrics?: Metric[];
  scores?: Score[];
}

export interface LandmarkFrameMetrics {
  frame_number: number;
  timestamp: string;
  metrics: Record<string, number>;
}

export interface Report {
  report_id: string;
  session_id: string;
  pdf_url: string;
  narrative_text: string | null;
  generated_at: string;
}

export interface CameraDetectItem {
  index: number;
  resolution: string;
  fps: number;
  name: string;
  backend: string;
  is_live: boolean;
  preview: string | null;
}

export interface CameraDetectResponse {
  cameras: CameraDetectItem[];
  count: number;
}

export interface HealthResponse {
  status: string;
  service: string;
}

export interface PipelineRunResponse {
  session_id: string;
  athlete_id: string;
  assessment_type: string;
  camera_ids: string[];
  status: string;
  message: string;
}

// ── session_hub WebSocket message shapes ────────────────────────────────

export interface HubStatusMessage {
  type: "status";
  camera_id?: string;
  position?: string;
  value: string;
}

export interface HubFrameMessage {
  type: "frame";
  camera_id: string;
  position: string;
  frame: string;
  metrics: Record<string, number>;
}

export interface HubCalibrationProgressMessage {
  type: "calibration_progress";
  camera_id: string;
  position: string;
  detections: number;
  coverage_pct: number;
  frames_processed: number;
  board_visible: boolean;
}

export interface HubExtrinsicProgressMessage {
  type: "extrinsic_progress";
  camera_id: string;
  position: string;
  count: number;
  board_detected: boolean;
}

export type HubMessage = HubStatusMessage | HubFrameMessage | HubCalibrationProgressMessage | HubExtrinsicProgressMessage;
