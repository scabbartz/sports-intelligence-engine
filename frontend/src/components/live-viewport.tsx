"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { calibrateSession, startRecording, stopRecording } from "@/lib/api";

const WS_HOST =
  process.env.NEXT_PUBLIC_API_URL
    ?.replace(/^https?:\/\//, "")
    .replace(/\/.*$/, "") || "localhost:8001";

// MediaPipe pose connections for skeleton drawing
const POSE_CONNECTIONS: [number, number][] = [
  // Face
  [0, 1], [1, 2], [2, 3], [3, 7], [0, 4], [4, 5], [5, 6], [6, 8],
  // Torso
  [9, 10], [11, 12],
  // Left arm
  [11, 13], [13, 15], [15, 17], [15, 19], [15, 21],
  // Right arm
  [12, 14], [14, 16], [16, 18], [16, 20], [16, 22],
  // Torso to hips
  [11, 23], [12, 24], [23, 24],
  // Left leg
  [23, 25], [25, 27], [27, 29], [27, 31],
  // Right leg
  [24, 26], [26, 28], [28, 30], [28, 32],
];

const JOINT_COLORS: Record<string, string> = {
  knee_angle_left: "#34d399",
  knee_angle_right: "#34d399",
  hip_angle_left: "#60a5fa",
  hip_angle_right: "#60a5fa",
  trunk_angle: "#f59e0b",
};

interface StreamFrame {
  frame?: string;
  landmarks?: number[][];
  metrics?: Record<string, number>;
  fps?: number;
}

interface LiveMetrics {
  [key: string]: number;
}

interface MetricsLogEntry {
  timestamp: number;
  metrics: LiveMetrics;
}

const MAX_METRICS_LOG = 200;

export default function LiveSessionViewport({
  sessionId,
  cameraIndex,
}: {
  sessionId: string;
  cameraIndex?: number;
}) {
  const router = useRouter();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const frameRef = useRef<StreamFrame>({});
  const logScrollRef = useRef<HTMLDivElement>(null);

  const [connected, setConnected] = useState(false);
  const [metrics, setMetrics] = useState<LiveMetrics>({});
  const [metricsLog, setMetricsLog] = useState<MetricsLogEntry[]>([]);
  const [fps, setFps] = useState(0);
  const [sessionStatus, setSessionStatus] = useState("CREATED");
  const [isCalibrating, setIsCalibrating] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [actionError, setActionError] = useState("");
  const [streamLabel, setStreamLabel] = useState("");

  // Create hidden image for frame decoding
  useEffect(() => {
    const img = new Image();
    imgRef.current = img;
    img.onload = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      canvas.width = img.naturalWidth || 640;
      canvas.height = img.naturalHeight || 480;

      // Draw video frame
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

      // Draw skeleton overlay
      const landmarks = frameRef.current.landmarks;
      if (landmarks && landmarks.length >= 33) {
        drawSkeleton(ctx, landmarks, canvas.width, canvas.height);
      }

      // Stream label overlay
      const label = frameRef.current.landmarks ? "" : streamLabel;
      if (label) {
        ctx.fillStyle = "rgba(0,0,0,0.6)";
        ctx.fillRect(0, 0, canvas.width, 28);
        ctx.fillStyle = "#f59e0b";
        ctx.font = "12px monospace";
        ctx.fillText(label, 10, 19);
      }

      // FPS counter
      const currentFps = frameRef.current.fps || 0;
      if (currentFps > 0) {
        ctx.fillStyle = "rgba(0,0,0,0.5)";
        ctx.fillRect(canvas.width - 70, canvas.height - 24, 65, 20);
        ctx.fillStyle = "#34d399";
        ctx.font = "11px monospace";
        ctx.fillText(`${currentFps.toFixed(0)} fps`, canvas.width - 65, canvas.height - 9);
      }
    };

    return () => { img.onload = null; };
  }, [streamLabel]);

  // Draw MediaPipe skeleton
  const drawSkeleton = (
    ctx: CanvasRenderingContext2D,
    landmarks: number[][],
    w: number,
    h: number
  ) => {
    // Draw connections
    ctx.strokeStyle = "rgba(52, 211, 153, 0.7)";
    ctx.lineWidth = 2;
    for (const [i, j] of POSE_CONNECTIONS) {
      const a = landmarks[i];
      const b = landmarks[j];
      if (!a || !b) continue;
      const ax = a[0] * w;
      const ay = a[1] * h;
      const bx = b[0] * w;
      const by = b[1] * h;
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(bx, by);
      ctx.stroke();
    }

    // Draw landmarks
    for (let i = 0; i < landmarks.length; i++) {
      const lm = landmarks[i];
      if (!lm || lm.length < 4) continue;
      const x = lm[0] * w;
      const y = lm[1] * h;
      const visibility = lm[3] || 0;

      if (visibility < 0.5) continue;

      ctx.fillStyle = "#34d399";
      ctx.beginPath();
      ctx.arc(x, y, 3, 0, Math.PI * 2);
      ctx.fill();
    }
  };

  // WebSocket connection
  const connect = useCallback(() => {
    const protocol = window.location.protocol === "https:" ? "wss" : "ws";
    let url = `${protocol}://${WS_HOST}/api/v1/ws/session/${sessionId}/stream`;
    if (cameraIndex !== undefined && cameraIndex >= 0) {
      url += `?camera_index=${cameraIndex}`;
    }

    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      setActionError("");
    };

    ws.onmessage = (event) => {
      try {
        const data: StreamFrame = JSON.parse(event.data);
        frameRef.current = data;

        if (data.frame) {
          if (imgRef.current) {
            imgRef.current.src = `data:image/jpeg;base64,${data.frame}`;
          }
        }

        if (data.metrics) {
          setMetrics(data.metrics);
          setMetricsLog((prev) => {
            const next = [...prev, { timestamp: Date.now(), metrics: data.metrics! }];
            return next.length > MAX_METRICS_LOG ? next.slice(-MAX_METRICS_LOG) : next;
          });
        }

        if (data.fps) {
          setFps(data.fps);
        }

        if (data.landmarks) {
          setStreamLabel("");
        }
      } catch {
        // Ignore parse errors
      }
    };

    ws.onclose = () => {
      setConnected(false);
      // Auto-reconnect after 2s
      setTimeout(() => {
        if (wsRef.current === ws) connect();
      }, 2000);
    };

    ws.onerror = () => {
      // Will trigger onclose
    };
  }, [sessionId, cameraIndex]);

  useEffect(() => {
    connect();
    return () => {
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [connect]);

  // Auto-scroll the metrics log to the latest entry
  useEffect(() => {
    const el = logScrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [metricsLog]);

  // Recording actions
  const handleCalibrate = async () => {
    setIsCalibrating(true);
    setActionError("");
    try {
      await calibrateSession(sessionId);
      setSessionStatus("VALIDATED");
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Calibration failed");
    }
    setIsCalibrating(false);
  };

  const handleStartRecord = async () => {
    setIsRecording(true);
    setActionError("");
    try {
      await startRecording(sessionId);
      setSessionStatus("RECORDING");
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Failed to start recording");
    }
    setIsRecording(false);
  };

  const handleStopRecord = async () => {
    setIsRecording(true);
    setActionError("");
    try {
      await stopRecording(sessionId);
      setSessionStatus("PROCESSING");
      // Finalization runs synchronously on the backend, so the session is
      // already COMPLETED (or FAILED) by the time this resolves — refresh
      // the page so it switches from the live viewport to the results view.
      router.refresh();
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Failed to stop recording");
    }
    setIsRecording(false);
  };

  const metricLabels: Record<string, string> = {
    knee_angle_left: "Knee L",
    knee_angle_right: "Knee R",
    hip_angle_left: "Hip L",
    hip_angle_right: "Hip R",
    trunk_angle: "Trunk",
  };

  return (
    <div className="space-y-4">
      {/* Viewport */}
      <div className="relative bg-black rounded-xl overflow-hidden border border-slate-700">
        <canvas
          ref={canvasRef}
          width={640}
          height={480}
          className="w-full h-auto bg-slate-900"
        />

        {/* Connection status overlay */}
        <div className="absolute top-3 left-3 flex items-center gap-2">
          <span
            className={`w-2.5 h-2.5 rounded-full ${
              connected ? "bg-emerald-400 shadow-[0_0_8px_rgba(16,185,129,0.6)]" : "bg-red-400 animate-pulse"
            }`}
          />
          <span className={`text-xs font-medium ${connected ? "text-emerald-400" : "text-red-400"}`}>
            {connected ? `Live · ${fps.toFixed(0)} fps` : "Connecting…"}
          </span>
        </div>

        {/* Session status badge */}
        <div className="absolute top-3 right-3">
          <span
            className={`text-xs px-2 py-1 rounded-full font-medium ${
              sessionStatus === "RECORDING"
                ? "bg-red-600 text-white animate-pulse"
                : sessionStatus === "PROCESSING"
                ? "bg-purple-600 text-white"
                : sessionStatus === "VALIDATED"
                ? "bg-blue-600 text-white"
                : "bg-slate-700 text-slate-300"
            }`}
          >
            {sessionStatus === "RECORDING" ? "● REC" : sessionStatus}
          </span>
        </div>
      </div>

      {/* Real-time metrics */}
      {Object.keys(metrics).length > 0 && (
        <div className="grid grid-cols-3 md:grid-cols-5 gap-2">
          {Object.entries(metrics).map(([key, value]) => (
            <div
              key={key}
              className="bg-slate-800/50 rounded-lg p-3 text-center"
            >
              <p className="text-[10px] text-slate-500 uppercase tracking-wide mb-1">
                {metricLabels[key] || key}
              </p>
              <p
                className="text-lg font-bold"
                style={{ color: JOINT_COLORS[key] || "#34d399" }}
              >
                {value.toFixed(1)}°
              </p>
            </div>
          ))}
        </div>
      )}

      {/* Scrollable real-time metrics log */}
      {metricsLog.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-xl p-3">
          <p className="text-[10px] text-slate-500 uppercase tracking-wide mb-2 px-1">
            Live Metrics Feed
          </p>
          <div ref={logScrollRef} className="max-h-48 overflow-y-auto font-mono text-xs space-y-1 pr-1">
            {metricsLog.map((entry, i) => (
              <div key={i} className="flex flex-wrap gap-x-3 gap-y-0.5 text-slate-400 px-1">
                <span className="text-slate-600">
                  {new Date(entry.timestamp).toLocaleTimeString()}
                </span>
                {Object.entries(entry.metrics).map(([key, value]) => (
                  <span key={key} style={{ color: JOINT_COLORS[key] || "#34d399" }}>
                    {metricLabels[key] || key}: {value.toFixed(1)}°
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Recording CTAs */}
      <div className="flex flex-wrap gap-3">
        <button
          onClick={handleCalibrate}
          disabled={isCalibrating || isRecording || sessionStatus === "RECORDING"}
          className={`px-5 py-2.5 rounded-lg text-sm font-semibold transition-all duration-200 ${
            isCalibrating
              ? "bg-blue-800 text-blue-300 cursor-wait"
              : sessionStatus === "RECORDING" || sessionStatus === "PROCESSING"
              ? "bg-slate-800 text-slate-600 cursor-not-allowed"
              : "bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-900/20"
          }`}
        >
          {isCalibrating ? (
            <span className="flex items-center gap-2">
              <span className="w-4 h-4 border-2 border-blue-300 border-t-transparent rounded-full animate-spin" />
              Calibrating…
            </span>
          ) : (
            "⬡ Calibrate Cameras"
          )}
        </button>

        {sessionStatus !== "RECORDING" ? (
          <button
            onClick={handleStartRecord}
            disabled={isCalibrating || isRecording || sessionStatus === "PROCESSING"}
            className={`px-5 py-2.5 rounded-lg text-sm font-semibold transition-all duration-200 ${
              isRecording || sessionStatus === "PROCESSING"
                ? "bg-slate-800 text-slate-600 cursor-not-allowed"
                : "bg-red-600 hover:bg-red-500 text-white shadow-lg shadow-red-900/20"
            }`}
          >
            {isRecording ? (
              <span className="flex items-center gap-2">
                <span className="w-4 h-4 border-2 border-red-300 border-t-transparent rounded-full animate-spin" />
                Starting…
              </span>
            ) : (
              "● Start Recording"
            )}
          </button>
        ) : (
          <button
            onClick={handleStopRecord}
            disabled={isRecording}
            className="px-5 py-2.5 rounded-lg text-sm font-semibold bg-slate-700 hover:bg-slate-600 text-white transition shadow-lg animate-pulse"
          >
            {isRecording ? (
              <span className="flex items-center gap-2">
                <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                Stopping…
              </span>
            ) : (
              "■ Stop Recording"
            )}
          </button>
        )}
      </div>

      {/* Error */}
      {actionError && (
        <div className="bg-red-950/30 border border-red-800/50 rounded-lg p-3 text-sm text-red-400">
          {actionError}
        </div>
      )}
    </div>
  );
}
