"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { QRCodeSVG } from "qrcode.react";
import {
  getSession,
  getSessionCameras,
  startCameraCalibration,
  startExtrinsicCalibration,
  startRecording,
  stopRecording,
  stopCapture,
  calibrationBoardUrl,
} from "@/lib/api";
import { Card, StatusBadge, PageHeader } from "@/components/ui";
import type { Camera, Session, HubMessage } from "@/lib/types";

const WS_HOST =
  process.env.NEXT_PUBLIC_API_URL
    ?.replace(/^https?:\/\//, "")
    .replace(/\/.*$/, "") || "localhost:8001";

interface ConnectionInfo {
  join_url: string;
  expires_at: string;
}

interface FrameMetrics {
  [key: string]: number;
}

const METRIC_LABELS: Record<string, string> = {
  knee_angle_left: "Knee L",
  knee_angle_right: "Knee R",
  hip_angle_left: "Hip L",
  hip_angle_right: "Hip R",
  trunk_angle: "Trunk",
};

function loadCameraMode(sessionId: string): "local" | "remote" {
  try {
    return (sessionStorage.getItem(`camera-mode-${sessionId}`) as "local" | null) ?? "remote";
  } catch {
    return "remote";
  }
}

// Connection links (with raw tokens) are only available right after
// creation — stashed in sessionStorage by the session-creation page.
function loadStashedConnections(sessionId: string): Record<string, ConnectionInfo> {
  try {
    const raw = sessionStorage.getItem(`camera-connections-${sessionId}`);
    if (!raw) return {};
    const list: Array<{ camera_id: string; join_url: string; expires_at: string }> = JSON.parse(raw);
    const map: Record<string, ConnectionInfo> = {};
    list.forEach((c) => {
      map[c.camera_id] = { join_url: c.join_url, expires_at: c.expires_at };
    });
    return map;
  } catch {
    return {};
  }
}

export default function CaptureDashboardPage() {
  const params = useParams<{ id: string }>();
  const sessionId = params.id;
  const router = useRouter();
  const wsRef = useRef<WebSocket | null>(null);

  const [session, setSession] = useState<Session | null>(null);
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [statusMap, setStatusMap] = useState<Record<string, string>>({});
  const [frames, setFrames] = useState<Record<string, string>>({});
  const [metricsMap, setMetricsMap] = useState<Record<string, FrameMetrics>>({});
  const [coverageMap, setCoverageMap] = useState<Record<string, { detections: number; coverage_pct: number; frames_processed: number; board_visible: boolean }>>({});
  const [extrinsicProgressMap, setExtrinsicProgressMap] = useState<Record<string, { count: number; board_detected: boolean }>>({});
  const [connections] = useState<Record<string, ConnectionInfo>>(() => loadStashedConnections(sessionId));
  const [isLocalMode] = useState<boolean>(() => loadCameraMode(sessionId) === "local");
  const [loading, setLoading] = useState(true);
  const [actionError, setActionError] = useState("");
  const [actionLoading, setActionLoading] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [extrinsicCountdown, setExtrinsicCountdown] = useState<number | null>(null);

  const reload = useCallback(async () => {
    const [s, cams] = await Promise.all([
      getSession(sessionId).catch(() => null),
      getSessionCameras(sessionId).catch(() => []),
    ]);
    if (s) setSession(s);
    setCameras(cams);
    setStatusMap((prev) => {
      const next = { ...prev };
      cams.forEach((c) => {
        if (!(c.camera_id in next)) next[c.camera_id] = c.connection_status;
      });
      return next;
    });
    setLoading(false);
  }, [sessionId]);

  useEffect(() => {
    const t = setTimeout(() => reload(), 0);
    return () => clearTimeout(t);
  }, [reload]);

  // Release local camera handles when the operator navigates away so the
  // next detect call isn't blocked by MSMF exclusive-access locks.
  useEffect(() => {
    if (!isLocalMode) return;
    return () => {
      stopCapture(sessionId).catch(() => {});
    };
  }, [sessionId, isLocalMode]);

  // Operator dashboard WebSocket — relays status/frame/calibration events.
  useEffect(() => {
    let cancelled = false;
    let reconnectAttempt = 0;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;

    const handleMessage = (event: MessageEvent) => {
      try {
        const msg: HubMessage = JSON.parse(event.data);
        if (msg.type === "status" && msg.camera_id) {
          const cameraId = msg.camera_id;
          setStatusMap((prev) => ({ ...prev, [cameraId]: msg.value }));
          if (msg.value !== "CALIBRATING") {
            setCoverageMap((prev) => {
              const next = { ...prev };
              delete next[cameraId];
              return next;
            });
          }
          if (msg.value !== "CALIBRATING_EXTRINSIC") {
            setExtrinsicProgressMap((prev) => {
              const next = { ...prev };
              delete next[cameraId];
              return next;
            });
          }
          if (msg.value === "CALIBRATED") {
            reload();
          }
        } else if (msg.type === "frame") {
          setFrames((prev) => ({ ...prev, [msg.camera_id]: msg.frame }));
          setMetricsMap((prev) => ({ ...prev, [msg.camera_id]: msg.metrics }));
        } else if (msg.type === "calibration_progress") {
          setCoverageMap((prev) => ({
            ...prev,
            [msg.camera_id]: {
              detections: msg.detections,
              coverage_pct: msg.coverage_pct,
              frames_processed: msg.frames_processed,
              board_visible: msg.board_visible,
            },
          }));
        } else if (msg.type === "extrinsic_progress") {
          setExtrinsicProgressMap((prev) => ({
            ...prev,
            [msg.camera_id]: { count: msg.count, board_detected: msg.board_detected },
          }));
        }
      } catch {
        // Ignore malformed messages
      }
    };

    const connect = () => {
      if (cancelled) return;
      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(`${protocol}://${WS_HOST}/api/v1/ws/session/${sessionId}/monitor`);
      wsRef.current = ws;
      ws.onmessage = handleMessage;
      ws.onclose = () => {
        if (!cancelled) {
          const delays = [1500, 3000, 5000, 10000, 15000];
          const delay = delays[Math.min(reconnectAttempt, delays.length - 1)];
          reconnectAttempt++;
          reconnectTimer = setTimeout(connect, delay);
        }
      };
      ws.onerror = () => {};
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer !== undefined) clearTimeout(reconnectTimer);
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [sessionId, reload]);

  // Extrinsic-calibration countdown
  useEffect(() => {
    if (extrinsicCountdown === null) return;
    if (extrinsicCountdown <= 0) {
      const t = setTimeout(() => {
        setExtrinsicCountdown(null);
        reload();
      }, 0);
      return () => clearTimeout(t);
    }
    const t = setTimeout(() => setExtrinsicCountdown((c) => (c !== null ? c - 1 : null)), 1000);
    return () => clearTimeout(t);
  }, [extrinsicCountdown, reload]);

  const remoteCameras = cameras.filter((c) => c.is_remote);
  // Show all cameras (local + remote) in tiles — local cameras have is_remote=false
  const allCameras = cameras;
  const allCalibrated = allCameras.length > 0 &&
    allCameras.every((c) => (statusMap[c.camera_id] || c.connection_status) === "CALIBRATED");
  const someConnected = allCameras.some(
    (c) => ["CONNECTED", "CALIBRATED"].includes(statusMap[c.camera_id] || c.connection_status)
  );
  const isRecording = session?.status === "RECORDING";
  const isProcessing = session?.status === "PROCESSING" || session?.status === "COMPLETED";
  const busy = actionLoading || extrinsicCountdown !== null;

  const handleStartCalibration = async (camera: Camera) => {
    setActionError("");
    setActionLoading(true);
    try {
      await startCameraCalibration(sessionId, camera.camera_id);
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Failed to start calibration");
    }
    setActionLoading(false);
  };

  const handleExtrinsic = async () => {
    setActionError("");
    setActionLoading(true);
    try {
      const res = await startExtrinsicCalibration(sessionId);
      setExtrinsicCountdown(res.duration_seconds);
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Failed to start extrinsic calibration");
    }
    setActionLoading(false);
  };

  const handleStart = async () => {
    setActionError("");
    setActionLoading(true);
    try {
      await startRecording(sessionId);
      setSession((s) => (s ? { ...s, status: "RECORDING" } : s));
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Failed to start recording");
    }
    setActionLoading(false);
  };

  const handleStop = async () => {
    setActionError("");
    setActionLoading(true);
    try {
      await stopRecording(sessionId);
      sessionStorage.removeItem(`camera-connections-${sessionId}`);
      router.push(`/sessions/${sessionId}`);
    } catch (e: unknown) {
      setActionError(e instanceof Error ? e.message : "Failed to stop recording");
    }
    setActionLoading(false);
  };

  const copyLink = async (cameraId: string, url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      setCopiedId(cameraId);
      setTimeout(() => setCopiedId((id) => (id === cameraId ? null : id)), 1500);
    } catch {
      // Clipboard API unavailable — the link is still selectable as text.
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-3 py-16 justify-center text-slate-400">
        <span className="w-5 h-5 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin" />
        <span className="text-sm">Loading session…</span>
      </div>
    );
  }

  if (!session) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-center">
        <span className="text-5xl mb-4 opacity-30">◎</span>
        <h1 className="text-xl font-bold text-slate-400 mb-2">Session not found</h1>
        <Link href="/sessions" className="text-emerald-400 hover:underline text-sm font-medium">
          ← Back to sessions
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Link href="/sessions" className="hover:text-slate-300 transition">Sessions</Link>
        <span>/</span>
        <Link href={`/sessions/${sessionId}`} className="hover:text-slate-300 transition font-mono text-xs">
          {sessionId.slice(0, 12)}…
        </Link>
        <span>/</span>
        <span className="text-slate-300">capture</span>
      </div>

      <PageHeader
        title={isLocalMode ? "Local Capture" : "Remote Capture"}
        subtitle={`${session.assessment_name || session.assessment_type} · ${session.athlete_name || session.athlete_id}`}
        action={<StatusBadge status={session.status} />}
      />

      {isProcessing && (
        <Card className="p-5 bg-purple-950/20 border-purple-800/40">
          <p className="text-sm text-purple-300">
            Recording finished and is now processing. Camera links have been revoked.
          </p>
          <Link href={`/sessions/${sessionId}`} className="text-sm text-emerald-400 hover:underline font-medium mt-2 inline-block">
            View session results →
          </Link>
        </Card>
      )}

      {/* Calibration board */}
      <Card className="p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-white">ChArUco calibration board</p>
          <p className="text-xs text-slate-500 mt-1">
            Print at 100% scale (&quot;actual size&quot;) — every camera calibrates against this board.
          </p>
        </div>
        <a
          href={calibrationBoardUrl(sessionId)}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-2 bg-slate-800 hover:bg-slate-700 text-white px-4 py-2 rounded-lg text-sm font-medium transition shrink-0"
        >
          📄 Open PDF
        </a>
      </Card>

      {/* Global controls */}
      {!isProcessing && (
        <Card className="p-5">
          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={handleExtrinsic}
              disabled={!allCalibrated || busy || isRecording}
              className={`px-5 py-2.5 rounded-lg text-sm font-semibold transition-all duration-200 ${
                !allCalibrated || busy || isRecording
                  ? "bg-slate-800 text-slate-600 cursor-not-allowed"
                  : "bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-900/20"
              }`}
            >
              {extrinsicCountdown !== null
                ? `⬡ Show board to all cameras… ${extrinsicCountdown}s`
                : "⬡ Run Extrinsic Calibration"}
            </button>

            {!isRecording ? (
              <button
                onClick={handleStart}
                disabled={!someConnected || busy}
                className={`px-5 py-2.5 rounded-lg text-sm font-semibold transition-all duration-200 ${
                  !someConnected || busy
                    ? "bg-slate-800 text-slate-600 cursor-not-allowed"
                    : "bg-red-600 hover:bg-red-500 text-white shadow-lg shadow-red-900/20"
                }`}
              >
                ● Start Assessment
              </button>
            ) : (
              <button
                onClick={handleStop}
                disabled={actionLoading}
                className="px-5 py-2.5 rounded-lg text-sm font-semibold bg-slate-700 hover:bg-slate-600 text-white transition shadow-lg animate-pulse"
              >
                ■ Stop
              </button>
            )}

            {!allCalibrated && someConnected && (
              <span className="text-xs text-slate-500">
                Calibration skipped — cameras connected. You can start without calibrating.
              </span>
            )}
            {!someConnected && (
              <span className="text-xs text-slate-500">
                Waiting for at least one camera to connect before starting.
              </span>
            )}
          </div>

          {actionError && (
            <div className="mt-3 bg-red-950/30 border border-red-800/50 rounded-lg p-3 text-sm text-red-400">
              {actionError}
            </div>
          )}
        </Card>
      )}

      {/* Camera tiles */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {allCameras.map((camera) => {
          const cStatus = statusMap[camera.camera_id] || camera.connection_status;
          const frame = frames[camera.camera_id];
          const metrics = metricsMap[camera.camera_id];
          const coverage = coverageMap[camera.camera_id];
          const conn = connections[camera.camera_id];

          return (
            <Card key={camera.camera_id} className="p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-white">{camera.position}</span>
                <StatusBadge status={cStatus} />
              </div>

              {frame ? (
                <div className="relative bg-black rounded-lg overflow-hidden border border-slate-800">
                  {/* eslint-disable-next-line @next/next/no-img-element -- base64 data URI, not eligible for next/image optimization */}
                  <img
                    src={`data:image/jpeg;base64,${frame}`}
                    alt={`${camera.position} feed`}
                    className="w-full h-auto"
                  />
                  {cStatus === "RECORDING" && (
                    <span className="absolute top-2 right-2 text-xs px-2 py-1 rounded-full bg-red-600 text-white font-medium animate-pulse">
                      ● REC
                    </span>
                  )}
                </div>
              ) : conn ? (
                <div className="flex flex-col items-center gap-3 py-4">
                  <div className="bg-white p-2 rounded-lg">
                    <QRCodeSVG value={conn.join_url} size={140} />
                  </div>
                  <a
                    href={conn.join_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white px-4 py-2 rounded-lg text-sm font-medium transition"
                  >
                    Open Camera — {camera.position}
                  </a>
                  <div className="flex items-center gap-2 w-full">
                    <input
                      readOnly
                      value={conn.join_url}
                      onFocus={(e) => e.target.select()}
                      className="flex-1 bg-slate-800 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-400 truncate"
                    />
                    <button
                      onClick={() => copyLink(camera.camera_id, conn.join_url)}
                      className="text-xs text-emerald-400 hover:text-emerald-300 transition font-medium shrink-0"
                    >
                      {copiedId === camera.camera_id ? "Copied!" : "Copy"}
                    </button>
                  </div>
                </div>
              ) : isLocalMode && cStatus === "PENDING" ? (
                <div className="flex flex-col items-center justify-center py-10 gap-3 text-slate-400">
                  <span className="text-2xl">📵</span>
                  <span className="text-sm font-medium text-amber-400">Camera offline</span>
                  <span className="text-xs text-slate-500 text-center">
                    Could not connect to this camera.<br />
                    For IP Webcam: open the app on the phone → tap <strong className="text-slate-300">Start server</strong> → check the IP matches what you entered.
                  </span>
                </div>
              ) : isLocalMode ? (
                <div className="flex flex-col items-center justify-center py-10 gap-2 text-slate-400">
                  <span className="w-5 h-5 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin" />
                  <span className="text-sm">Starting local camera…</span>
                  <span className="text-xs text-slate-600">Make sure IP Webcam is running on the phone</span>
                </div>
              ) : (
                <div className="flex items-center justify-center py-10 text-slate-500 text-sm">
                  {cStatus === "PENDING" ? "Waiting for connection link…" : "Connecting…"}
                </div>
              )}

              {cStatus === "CALIBRATING" && (
                <div className="space-y-2 pt-0.5">
                  {/* Live board-visible flash */}
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className={`w-2 h-2 rounded-full shrink-0 ${coverage?.board_visible ? "bg-emerald-400" : "bg-blue-400 animate-pulse"}`} />
                      <span className="text-xs font-medium text-blue-300">
                        {coverage?.board_visible
                          ? "Board detected!"
                          : coverage && coverage.frames_processed > 0
                            ? "Board not in view — move it closer"
                            : "Waiting for camera frames…"}
                      </span>
                    </div>
                    {coverage && coverage.frames_processed > 0 && (
                      <span className="text-[10px] text-slate-600">
                        {coverage.frames_processed} frames
                      </span>
                    )}
                  </div>

                  {/* Detection progress bar */}
                  <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-blue-500 transition-all duration-300"
                      style={{ width: `${coverage ? Math.min(coverage.coverage_pct, 100) : 0}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-[10px] text-slate-500">
                    <span>{coverage ? `${coverage.coverage_pct.toFixed(0)}% coverage` : "0% coverage"}</span>
                    <span>{coverage ? coverage.detections : 0}/30 detections</span>
                  </div>

                  {coverage && coverage.coverage_pct >= 70 && coverage.detections >= 30 && (
                    <p className="text-[10px] text-blue-300 animate-pulse font-medium">
                      ⚙ Computing calibration…
                    </p>
                  )}
                </div>
              )}

              {cStatus === "CALIBRATING_EXTRINSIC" && (
                <div className="space-y-2 pt-0.5">
                  <div className="flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-yellow-400 animate-pulse shrink-0" />
                    <span className="text-xs text-yellow-300 font-medium">
                      Collecting extrinsic frames…
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] text-slate-400">
                      {extrinsicProgressMap[camera.camera_id]
                        ? `${extrinsicProgressMap[camera.camera_id].count} board detections`
                        : "Waiting for board…"}
                    </span>
                    {extrinsicProgressMap[camera.camera_id]?.board_detected && (
                      <span className="text-[10px] text-emerald-400 font-medium">✓ Board visible</span>
                    )}
                  </div>
                </div>
              )}

              {metrics && Object.keys(metrics).length > 0 && (
                <div className="grid grid-cols-3 gap-1.5">
                  {Object.entries(metrics).map(([key, value]) => (
                    <div key={key} className="bg-slate-800/50 rounded-md p-1.5 text-center">
                      <p className="text-[9px] text-slate-500 uppercase tracking-wide">
                        {METRIC_LABELS[key] || key}
                      </p>
                      <p className="text-sm font-bold text-emerald-400">{value.toFixed(1)}°</p>
                    </div>
                  ))}
                </div>
              )}

              {cStatus === "CONNECTED" && (
                <button
                  onClick={() => handleStartCalibration(camera)}
                  disabled={busy}
                  className="w-full bg-blue-600 hover:bg-blue-500 disabled:bg-slate-800 disabled:text-slate-600 text-white py-2 rounded-lg text-sm font-semibold transition"
                >
                  Start Calibration
                </button>
              )}

              {cStatus === "CALIBRATED" && (
                <button
                  onClick={() => handleStartCalibration(camera)}
                  disabled={busy || isRecording}
                  className="w-full bg-slate-800 hover:bg-slate-700 disabled:text-slate-600 text-slate-300 py-2 rounded-lg text-xs font-medium transition"
                >
                  Recalibrate
                </button>
              )}
            </Card>
          );
        })}
      </div>

      {allCameras.length === 0 && (
        <Card className="p-8 text-center">
          <span className="text-3xl opacity-30">◎</span>
          <p className="text-slate-500 text-sm mt-3">No cameras configured for this session.</p>
        </Card>
      )}
    </div>
  );
}
