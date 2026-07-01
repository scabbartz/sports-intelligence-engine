import { Athlete, Assessment, Session, Camera, CameraConnection, Report, HealthResponse, CameraDetectResponse, PipelineRunResponse, LandmarkFrameMetrics } from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

async function fetchAPI<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...options?.headers },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    // FastAPI returns {detail: [...]} — extract message from array items
    const detail = Array.isArray(err.detail)
      ? err.detail.map((d: { msg: string }) => d.msg).join("; ")
      : err.detail || `API error ${res.status}`;
    throw new Error(detail);
  }
  return res.json();
}

// Health
export async function getHealth(): Promise<HealthResponse> {
  return fetchAPI<HealthResponse>("/health");
}

// Athletes
export async function getAthletes(): Promise<Athlete[]> {
  return fetchAPI<Athlete[]>("/athletes");
}

export async function getAthlete(id: string): Promise<Athlete> {
  return fetchAPI<Athlete>(`/athletes/${id}`);
}

export async function createAthlete(data: Partial<Athlete>): Promise<Athlete> {
  return fetchAPI<Athlete>("/athletes", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

// Assessments
export async function getAssessments(): Promise<Assessment[]> {
  return fetchAPI<Assessment[]>("/assessments");
}

export async function getAssessment(id: string): Promise<Assessment> {
  return fetchAPI<Assessment>(`/assessments/${id}`);
}

// Sessions
export async function getSessions(): Promise<Session[]> {
  return fetchAPI<Session[]>("/sessions");
}

export async function getSession(id: string): Promise<Session> {
  return fetchAPI<Session>(`/sessions/${id}`);
}

// Cameras
export async function detectCameras(): Promise<CameraDetectResponse> {
  return fetchAPI<CameraDetectResponse>("/cameras/detect");
}

export async function getCameraPreview(index: number): Promise<{ index: number; preview: string | null }> {
  return fetchAPI(`/cameras/preview?index=${index}`);
}

export async function testStreamUrl(url: string): Promise<{ ok: boolean; message: string }> {
  return fetchAPI<{ ok: boolean; message: string }>(
    `/cameras/test-stream?url=${encodeURIComponent(url)}`
  );
}

export async function getSessionCameras(sessionId: string): Promise<Camera[]> {
  return fetchAPI<Camera[]>(`/sessions/${sessionId}/cameras`);
}

export async function getLandmarkFrames(sessionId: string): Promise<LandmarkFrameMetrics[]> {
  return fetchAPI<LandmarkFrameMetrics[]>(`/sessions/${sessionId}/landmark-frames`);
}

// Report
export async function generateReport(sessionId: string): Promise<Report> {
  return fetchAPI<Report>(`/sessions/${sessionId}/report`, {
    method: "POST",
  });
}

export async function getReport(sessionId: string): Promise<Report> {
  return fetchAPI<Report>(`/sessions/${sessionId}/report`);
}

// Pipeline — creates a session and kicks off the Celery chain
export async function runPipeline(data: {
  athlete_id: string;
  assessment_type: string;
  camera_indices: number[];
  skip_calibration?: boolean;
}): Promise<PipelineRunResponse> {
  return fetchAPI<PipelineRunResponse>("/pipeline/run", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

// Session recording controls
export async function calibrateSession(
  sessionId: string
): Promise<{ status: string }> {
  return fetchAPI<{ status: string }>(`/sessions/${sessionId}/calibrate`, {
    method: "POST",
  });
}

export async function startRecording(
  sessionId: string
): Promise<{ status: string }> {
  return fetchAPI<{ status: string }>(`/sessions/${sessionId}/record/start`, {
    method: "POST",
  });
}

export async function stopRecording(
  sessionId: string
): Promise<{ status: string }> {
  return fetchAPI<{ status: string }>(`/sessions/${sessionId}/record/stop`, {
    method: "POST",
  });
}

export async function stopCapture(
  sessionId: string
): Promise<{ stopped: boolean }> {
  return fetchAPI<{ stopped: boolean }>(`/sessions/${sessionId}/capture/stop`, {
    method: "POST",
  });
}

// ── Remote multi-camera connections & calibration ───────────────────────

export async function createCameraConnections(
  sessionId: string,
  positions: string[]
): Promise<CameraConnection[]> {
  return fetchAPI<CameraConnection[]>(`/sessions/${sessionId}/cameras/connections`, {
    method: "POST",
    body: JSON.stringify({ positions }),
  });
}

export async function createLocalCameras(
  sessionId: string,
  cameras: Array<{ index?: number; url?: string; position: string }>
): Promise<Array<{ camera_id: string; position: string; source: string }>> {
  return fetchAPI(`/sessions/${sessionId}/cameras/local`, {
    method: "POST",
    body: JSON.stringify({ cameras }),
  });
}

export async function startCameraCalibration(
  sessionId: string,
  cameraId: string
): Promise<{ status: string; camera_id: string }> {
  return fetchAPI<{ status: string; camera_id: string }>(
    `/sessions/${sessionId}/cameras/${cameraId}/calibration/start`,
    { method: "POST" }
  );
}

export async function startExtrinsicCalibration(
  sessionId: string
): Promise<{ status: string; session_id: string; duration_seconds: number }> {
  return fetchAPI(`/sessions/${sessionId}/calibration/extrinsic`, {
    method: "POST",
  });
}

export function calibrationBoardUrl(sessionId: string): string {
  return `${API_URL}/sessions/${sessionId}/calibration/board`;
}
