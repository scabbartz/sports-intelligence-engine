"use client";

import { useEffect, useRef, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";

const WS_HOST =
  process.env.NEXT_PUBLIC_API_URL
    ?.replace(/^https?:\/\//, "")
    .replace(/\/.*$/, "") || "localhost:8001";

const CAPTURE_INTERVAL_MS = 140;
const RECONNECT_DELAYS = [1500, 3000, 5000, 10000, 15000];

interface StatusInfo {
  label: string;
  className: string;
}

const STATUS_INFO: Record<string, StatusInfo> = {
  PENDING: { label: "Connecting…", className: "bg-slate-800 text-slate-300" },
  CONNECTED: { label: "Connected — waiting for calibration to start", className: "bg-blue-900 text-blue-200" },
  CALIBRATING: { label: "Calibrating — show the ChArUco board to this camera", className: "bg-blue-700 text-white" },
  CALIBRATED: { label: "Calibrated ✓ — place the device in its recording position", className: "bg-emerald-700 text-white" },
  CALIBRATING_EXTRINSIC: { label: "Hold the board so ALL cameras can see it", className: "bg-amber-600 text-white" },
  RECORDING: { label: "● Recording…", className: "bg-red-700 text-white animate-pulse" },
  DONE: { label: "Done — you can close this page", className: "bg-slate-800 text-slate-300" },
  EXPIRED: { label: "This link has expired — you can close this page", className: "bg-slate-800 text-slate-400" },
};

export default function CapturePage() {
  const params = useParams<{ sessionId: string; cameraId: string }>();
  const searchParams = useSearchParams();
  const cameraId = params.cameraId;
  const token = searchParams.get("token") || "";

  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const intervalRef = useRef<number | undefined>(undefined);
  const statusRef = useRef("PENDING");

  const [status, setStatus] = useState("PENDING");
  const [coverage, setCoverage] = useState<{ detections: number; coverage_pct: number; frames_processed: number; board_visible: boolean } | null>(null);
  const [wsConnected, setWsConnected] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  useEffect(() => {
    if (!cameraId || !token) return;

    let cancelled = false;
    let reconnectAttempt = 0;
    let reconnectTimer: number | undefined;

    const stopCapture = () => {
      if (intervalRef.current !== undefined) {
        window.clearInterval(intervalRef.current);
        intervalRef.current = undefined;
      }
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    };

    const connectWS = () => {
      if (cancelled) return;

      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(
        `${protocol}://${WS_HOST}/api/v1/ws/capture/${cameraId}?token=${encodeURIComponent(token)}`
      );
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
        setReconnecting(false);
        reconnectAttempt = 0;
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!cancelled && statusRef.current !== "DONE" && statusRef.current !== "EXPIRED") {
          const delay = RECONNECT_DELAYS[Math.min(reconnectAttempt, RECONNECT_DELAYS.length - 1)];
          reconnectAttempt++;
          setReconnecting(true);
          reconnectTimer = window.setTimeout(connectWS, delay);
        }
      };

      ws.onerror = () => {};

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === "status" && typeof msg.value === "string") {
            setStatus(msg.value);
            if (msg.value !== "CALIBRATING") setCoverage(null);
            if (msg.value === "DONE" || msg.value === "EXPIRED") {
              stopCapture();
            }
          } else if (msg.type === "calibration_progress") {
            setCoverage({
              detections: msg.detections,
              coverage_pct: msg.coverage_pct,
              frames_processed: msg.frames_processed,
              board_visible: msg.board_visible,
            });
          }
        } catch {
          // Ignore malformed messages
        }
      };
    };

    async function start() {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment" },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          await videoRef.current.play().catch(() => {});
        }
      } catch {
        setError("Camera access was denied or is unavailable on this device.");
        return;
      }

      connectWS();

      intervalRef.current = window.setInterval(() => {
        const video = videoRef.current;
        const canvas = canvasRef.current;
        const ws = wsRef.current;
        if (!video || !canvas || !ws || ws.readyState !== WebSocket.OPEN) return;
        if (statusRef.current === "DONE" || statusRef.current === "EXPIRED") return;
        if (!video.videoWidth || !video.videoHeight) return;

        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(
          (blob) => {
            const currentWs = wsRef.current;
            if (blob && currentWs && currentWs.readyState === WebSocket.OPEN) {
              blob.arrayBuffer().then((buf) => currentWs.send(buf));
            }
          },
          "image/jpeg",
          0.7
        );
      }, CAPTURE_INTERVAL_MS);
    }

    start();

    return () => {
      cancelled = true;
      if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer);
      stopCapture();
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [cameraId, token]);

  const info = STATUS_INFO[status] || STATUS_INFO.PENDING;
  const isTerminal = status === "DONE" || status === "EXPIRED";
  const displayError = error || (!cameraId || !token ? "Missing camera ID or token in this link." : "");

  return (
    <div className="-mx-4 sm:-mx-6 lg:-mx-8 -my-8 min-h-[calc(100vh-4rem)] flex flex-col bg-black">
      <div className={`px-4 py-3 text-center text-sm font-semibold transition-colors ${info.className}`}>
        {info.label}

        {status === "CALIBRATING" && (
          <div className="mt-2 max-w-xs mx-auto space-y-1.5">
            <p className="text-xs font-semibold">
              {coverage?.board_visible
                ? "✓ Board detected — keep steady"
                : coverage && coverage.frames_processed > 0
                  ? "Board not in view — move it closer and fill the frame"
                  : "Waiting for frames…"}
            </p>
            <div className="h-2 bg-black/30 rounded-full overflow-hidden">
              <div
                className="h-full bg-white/90 transition-all duration-300"
                style={{ width: `${coverage ? Math.min(coverage.coverage_pct, 100) : 0}%` }}
              />
            </div>
            <p className="text-xs opacity-80">
              {coverage
                ? `${coverage.coverage_pct.toFixed(0)}% coverage · ${coverage.detections}/30 detections`
                : "0% coverage · 0/30 detections"}
            </p>
            {coverage && coverage.coverage_pct >= 70 && coverage.detections >= 30 && (
              <p className="text-xs opacity-90 animate-pulse">⚙ Computing calibration…</p>
            )}
          </div>
        )}
      </div>

      <div className="flex-1 relative bg-black">
        {!isTerminal ? (
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            className="absolute inset-0 w-full h-full object-cover"
          />
        ) : (
          <div className="absolute inset-0 flex items-center justify-center text-slate-400 text-sm px-6 text-center">
            {status === "DONE"
              ? "Recording complete. Thanks — you can close this page now."
              : "This link is no longer valid."}
          </div>
        )}
        <canvas ref={canvasRef} className="hidden" />
      </div>

      {displayError && (
        <div className="bg-red-950/80 text-red-300 text-sm p-3 text-center">{displayError}</div>
      )}

      {reconnecting && !isTerminal && !displayError && (
        <div className="bg-amber-950/80 text-amber-300 text-xs p-2 text-center flex items-center justify-center gap-2">
          <span className="w-3 h-3 border-2 border-amber-400 border-t-transparent rounded-full animate-spin shrink-0" />
          Connection lost — reconnecting…
        </div>
      )}

      {!wsConnected && !reconnecting && !isTerminal && !displayError && (
        <div className="bg-slate-900/80 text-slate-400 text-xs p-2 text-center">
          Connecting to session…
        </div>
      )}
    </div>
  );
}
