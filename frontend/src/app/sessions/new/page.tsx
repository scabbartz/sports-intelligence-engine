"use client";

import { useState, useEffect, Suspense } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import { getAthletes, getAssessments, detectCameras, runPipeline, createCameraConnections, createLocalCameras, testStreamUrl } from "@/lib/api";
import { Card } from "@/components/ui";
import type { Athlete, Assessment, CameraDetectItem } from "@/lib/types";

const DEFAULT_POSITIONS = ["Front", "Left", "Right", "Rear", "Overhead"];

// Wrapped in Suspense below — required by Next.js 15+ for useSearchParams().
function NewSessionForm() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const preselectedAthleteId = searchParams.get("athlete_id") || "";

  const [athletes, setAthletes] = useState<Athlete[]>([]);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [cameras, setCameras] = useState<CameraDetectItem[]>([]);
  const [previews, setPreviews] = useState<Record<number, string | null | "loading">>({});
  const [selectedAthlete, setSelectedAthlete] = useState(preselectedAthleteId);
  const [selectedAssessment, setSelectedAssessment] = useState("squat_assessment");
  const [selectedCameras, setSelectedCameras] = useState<number[]>([0]);
  const [cameraPositions, setCameraPositions] = useState<Record<number, string>>({});
  const [ipCameras, setIpCameras] = useState<Array<{ id: string; ip: string; position: string }>>([]);
  const [streamTestResults, setStreamTestResults] = useState<Record<string, { ok: boolean; message: string } | "testing">>({});
  const [captureMode, setCaptureMode] = useState<"local" | "remote">("local");
  const [positions, setPositions] = useState<string[]>(["Front", "Left", "Right"]);
  const [skipCalibration, setSkipCalibration] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<{ session_id: string; message: string } | null>(null);
  const [scanning, setScanning] = useState(true);

  useEffect(() => {
    Promise.all([
      getAthletes().catch(() => []),
      getAssessments().catch(() => []),
      detectCameras().catch(() => ({ cameras: [], count: 0 })),
    ]).then(([ath, asst, cam]) => {
      setAthletes(ath);
      setAssessments(asst.filter((a) => a.is_active));
      setCameras(cam.cameras);
      setScanning(false);
      // Auto-select all detected cameras (detect is now fast, all opened = live).
      setSelectedCameras(cam.cameras.map((c) => c.index));
      seedPreviews(cam.cameras);
    });
  }, []);

  // Detection now grabs a validated frame per camera and returns it inline as
  // `preview`, so we seed thumbnails directly — no concurrent per-camera
  // preview requests (those collided on the MSMF bus and timed out).
  const seedPreviews = (cams: CameraDetectItem[]) => {
    const seeded: Record<number, string | null> = {};
    cams.forEach((c) => { seeded[c.index] = c.preview ?? null; });
    setPreviews(seeded);
  };

  const toggleCamera = (index: number) => {
    setSelectedCameras((prev) =>
      prev.includes(index) ? prev.filter((i) => i !== index) : [...prev, index]
    );
  };

  const testIpCamera = async (cam: { id: string; ip: string }) => {
    if (!cam.ip.trim()) return;
    const raw = cam.ip.trim();
    const url = raw.startsWith("http") ? raw : `http://${raw}:8080/video`;
    setStreamTestResults((prev) => ({ ...prev, [cam.id]: "testing" }));
    try {
      const result = await testStreamUrl(url);
      setStreamTestResults((prev) => ({ ...prev, [cam.id]: result }));
    } catch (e: unknown) {
      setStreamTestResults((prev) => ({
        ...prev,
        [cam.id]: { ok: false, message: e instanceof Error ? e.message : "Test failed" },
      }));
    }
  };

  const addIpCamera = () => {
    const posIndex = selectedCameras.length + ipCameras.length;
    setIpCameras((prev) => [
      ...prev,
      { id: Math.random().toString(36).slice(2), ip: "", position: DEFAULT_POSITIONS[posIndex] || `Camera-${posIndex + 1}` },
    ]);
  };

  const removeIpCamera = (id: string) => setIpCameras((prev) => prev.filter((c) => c.id !== id));

  const updateIpCamera = (id: string, field: "ip" | "position", value: string) =>
    setIpCameras((prev) => prev.map((c) => (c.id === id ? { ...c, [field]: value } : c)));

  const addPosition = () => {
    setPositions((prev) => {
      const next = DEFAULT_POSITIONS.find((p) => !prev.includes(p)) || `Camera-${prev.length + 1}`;
      return [...prev, next];
    });
  };

  const removePosition = (index: number) => {
    setPositions((prev) => prev.filter((_, i) => i !== index));
  };

  const updatePosition = (index: number, value: string) => {
    setPositions((prev) => prev.map((p, i) => (i === index ? value : p)));
  };

  const handleStart = async () => {
    if (!selectedAthlete) { setError("Please select an athlete"); return; }
    if (!selectedAssessment) { setError("Please select an assessment"); return; }

    if (captureMode === "local" && selectedCameras.length === 0 && ipCameras.length === 0) {
      setError("Please select at least one camera");
      return;
    }

    if (captureMode === "local" && ipCameras.some((c) => !c.ip.trim())) {
      setError("Enter an IP address for every IP Webcam camera");
      return;
    }

    const trimmedPositions = positions.map((p) => p.trim());
    if (captureMode === "remote" && (trimmedPositions.length === 0 || trimmedPositions.some((p) => !p))) {
      setError("Please name every camera position");
      return;
    }

    setError("");
    setLoading(true);
    try {
      const totalLocalCameras = selectedCameras.length + ipCameras.length;
      const isMultiLocal = totalLocalCameras > 1 || ipCameras.length > 0;

      if (captureMode === "local" && !isMultiLocal) {
        // Single USB/built-in camera — existing live-view pipeline path
        const res = await runPipeline({
          athlete_id: selectedAthlete,
          assessment_type: selectedAssessment,
          camera_indices: selectedCameras,
          skip_calibration: skipCalibration,
        });
        setResult({ session_id: res.session_id, message: res.message });
        const camIdx = selectedCameras[0];
        setTimeout(() => router.push(`/sessions/${res.session_id}?camera_index=${camIdx}`), 2500);
      } else if (captureMode === "local") {
        // Multi-camera local (USB index + IP Webcam phones) — capture dashboard path
        const res = await runPipeline({
          athlete_id: selectedAthlete,
          assessment_type: selectedAssessment,
          camera_indices: [],
          skip_calibration: skipCalibration,
        });
        const indexSpecs = selectedCameras.map((idx, i) => ({
          index: idx,
          position: cameraPositions[idx] || DEFAULT_POSITIONS[i] || `Camera-${i + 1}`,
        }));
        const urlSpecs = ipCameras.map((cam, i) => {
          const raw = cam.ip.trim();
          const url = raw.startsWith("http") ? raw : `http://${raw}:8080/video`;
          return { url, position: cam.position || DEFAULT_POSITIONS[selectedCameras.length + i] || `Camera-${selectedCameras.length + i + 1}` };
        });
        const specs = [...indexSpecs, ...urlSpecs];
        await createLocalCameras(res.session_id, specs);
        try {
          sessionStorage.setItem(`camera-mode-${res.session_id}`, "local");
        } catch { /* sessionStorage unavailable */ }
        setResult({
          session_id: res.session_id,
          message: `Session created with ${specs.length} local camera(s). Redirecting to capture dashboard…`,
        });
        setTimeout(() => router.push(`/sessions/${res.session_id}/capture`), 1500);
      } else {
        const res = await runPipeline({
          athlete_id: selectedAthlete,
          assessment_type: selectedAssessment,
          camera_indices: [],
          skip_calibration: skipCalibration,
        });
        const connections = await createCameraConnections(res.session_id, trimmedPositions);
        try {
          sessionStorage.setItem(`camera-connections-${res.session_id}`, JSON.stringify(connections));
        } catch {
          // sessionStorage unavailable — QR/CTA links just won't render on the dashboard.
        }
        setResult({
          session_id: res.session_id,
          message: `Session created with ${trimmedPositions.length} remote camera link(s).`,
        });
        setTimeout(() => router.push(`/sessions/${res.session_id}/capture`), 1500);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to create session");
    }
    setLoading(false);
  };

  const athlete = athletes.find((a) => a.athlete_id === selectedAthlete);
  const selectedAss = assessments.find((a) => a.assessment_id === selectedAssessment);

  return (
    <div className="max-w-2xl mx-auto space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">New Assessment Session</h1>
        <p className="text-sm text-slate-400 mt-1.5">
          Configure athlete, assessment type, and cameras to begin.
        </p>
      </div>

      {/* Athlete */}
      <Card className="p-6">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
          1. Athlete
        </h2>
        {preselectedAthleteId && athlete ? (
          <div className="flex items-center gap-3 p-3 bg-slate-800/50 rounded-lg">
            <div className="w-9 h-9 rounded-lg bg-emerald-900/50 flex items-center justify-center text-emerald-400 font-bold text-sm">
              {athlete.first_name?.[0]}{athlete.last_name?.[0]}
            </div>
            <div>
              <p className="text-sm font-medium text-white">
                {athlete.first_name} {athlete.last_name}
              </p>
              <p className="text-xs text-slate-500">{athlete.sport} · {athlete.gender}</p>
            </div>
          </div>
        ) : (
          <select
            value={selectedAthlete}
            onChange={(e) => setSelectedAthlete(e.target.value)}
            className="w-full bg-slate-800 border border-slate-700 rounded-lg px-4 py-3 text-sm text-white focus:outline-none focus:ring-2 focus:ring-emerald-500/50 transition"
          >
            <option value="">Select an athlete…</option>
            {athletes.map((a) => (
              <option key={a.athlete_id} value={a.athlete_id}>
                {a.first_name} {a.last_name} — {a.sport || "No sport"}
              </option>
            ))}
          </select>
        )}
      </Card>

      {/* Assessment */}
      <Card className="p-6">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
          2. Assessment Type
        </h2>
        <div className="grid sm:grid-cols-2 gap-3">
          {assessments.map((a) => (
            <button
              key={a.assessment_id}
              onClick={() => setSelectedAssessment(a.assessment_id)}
              className={`text-left p-4 rounded-lg border transition-all duration-200 ${
                selectedAssessment === a.assessment_id
                  ? "border-emerald-500 bg-emerald-500/10 ring-1 ring-emerald-500/20"
                  : "border-slate-700 bg-slate-800/50 hover:border-slate-600"
              }`}
            >
              <p className="text-sm font-medium text-white">{a.assessment_name}</p>
              <p className="text-xs text-slate-500 mt-1 line-clamp-2">{a.description}</p>
              <p className="text-[10px] text-slate-600 mt-2">
                {a.minimum_cameras} camera{a.minimum_cameras !== 1 ? "s" : ""} min
              </p>
            </button>
          ))}
        </div>
      </Card>

      {/* Capture mode */}
      <Card className="p-6">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
          3. Capture Mode
        </h2>
        <div className="grid sm:grid-cols-2 gap-3">
          <button
            onClick={() => setCaptureMode("local")}
            className={`text-left p-4 rounded-lg border transition-all duration-200 ${
              captureMode === "local"
                ? "border-emerald-500 bg-emerald-500/10 ring-1 ring-emerald-500/20"
                : "border-slate-700 bg-slate-800/50 hover:border-slate-600"
            }`}
          >
            <p className="text-sm font-medium text-white">This device&apos;s webcam(s)</p>
            <p className="text-xs text-slate-500 mt-1">
              Use cameras connected directly to this computer.
            </p>
          </button>
          <button
            onClick={() => setCaptureMode("remote")}
            className={`text-left p-4 rounded-lg border transition-all duration-200 ${
              captureMode === "remote"
                ? "border-emerald-500 bg-emerald-500/10 ring-1 ring-emerald-500/20"
                : "border-slate-700 bg-slate-800/50 hover:border-slate-600"
            }`}
          >
            <p className="text-sm font-medium text-white">Remote multi-camera</p>
            <p className="text-xs text-slate-500 mt-1">
              Generate connection links for phones/laptops — each calibrates independently.
            </p>
          </button>
        </div>
      </Card>

      {/* Cameras */}
      {captureMode === "local" ? (
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide">
            4. Cameras
          </h2>
          <button
            onClick={async () => {
              setScanning(true);
              setError("");
              const cam = await detectCameras().catch(() => ({ cameras: [], count: 0 }));
              setCameras(cam.cameras);
              setSelectedCameras(cam.cameras.map((c) => c.index));
              setScanning(false);
              seedPreviews(cam.cameras);
            }}
            className="text-xs text-emerald-400 hover:text-emerald-300 transition font-medium"
          >
            {scanning ? "Scanning…" : "↻ Rescan"}
          </button>
        </div>

        {scanning ? (
          <div className="flex items-center gap-3 py-6 text-slate-400">
            <span className="w-5 h-5 border-2 border-emerald-400 border-t-transparent rounded-full animate-spin" />
            <span className="text-sm">Detecting cameras…</span>
          </div>
        ) : cameras.length === 0 ? (
          <div className="bg-amber-950/20 border border-amber-800/30 rounded-lg p-5">
            <div className="flex items-start gap-3">
              <span className="text-lg shrink-0">⚠️</span>
              <div>
                <p className="text-sm font-medium text-amber-300">No cameras detected</p>
                <p className="text-xs text-amber-400/70 mt-1">
                  Connect a camera and click Rescan. On Windows, check Privacy settings →
                  Camera and allow desktop apps.
                </p>
              </div>
            </div>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-sm text-emerald-400 font-medium">
                  {cameras.length} camera{cameras.length !== 1 ? "s" : ""} detected · {selectedCameras.length} selected
                </span>
              </div>
              <button
                onClick={() => {
                  if (selectedCameras.length === cameras.length) {
                    setSelectedCameras([]);
                  } else {
                    setSelectedCameras(cameras.map((c) => c.index));
                  }
                }}
                className="text-xs text-slate-400 hover:text-slate-200 transition font-medium"
              >
                {selectedCameras.length === cameras.length ? "Deselect all" : "Select all"}
              </button>
            </div>
            <div className="space-y-3">
              {cameras.map((cam, i) => {
                const selected = selectedCameras.includes(cam.index);
                const isMulti = selectedCameras.length > 1;
                const previewState = previews[cam.index];
                const previewData = typeof previewState === "string" && previewState !== "loading" ? previewState : null;
                const previewLoading = previewState === "loading";
                const noSignal = previewState === null;

                return (
                  <div
                    key={cam.index}
                    className={`rounded-lg border-2 transition-all duration-200 ${
                      selected
                        ? "border-emerald-500 bg-emerald-500/10"
                        : "border-slate-700 bg-slate-800/50"
                    }`}
                  >
                    <button
                      onClick={() => toggleCamera(cam.index)}
                      className="w-full text-left p-3"
                    >
                      <div className="flex items-start gap-3">
                        {/* Preview thumbnail */}
                        <div className="shrink-0 w-24 h-16 rounded-md overflow-hidden bg-slate-800 border border-slate-700 flex items-center justify-center">
                          {previewData ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={`data:image/jpeg;base64,${previewData}`}
                              alt={`${cam.name} preview`}
                              className="w-full h-full object-cover"
                            />
                          ) : previewLoading ? (
                            <span className="w-4 h-4 border-2 border-slate-500 border-t-slate-300 rounded-full animate-spin" />
                          ) : noSignal ? (
                            <span className="text-slate-600 text-[10px] text-center px-1">No signal</span>
                          ) : (
                            <span className="text-slate-700 text-[10px]">—</span>
                          )}
                        </div>

                        {/* Info */}
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span
                              className={`w-2 h-2 rounded-full shrink-0 ${
                                selected ? "bg-emerald-400 shadow-[0_0_8px_rgba(16,185,129,0.6)]" : "bg-emerald-600"
                              }`}
                            />
                            <span className="text-sm font-semibold text-white truncate">
                              {cam.name}
                            </span>
                            {noSignal ? (
                              <span className="shrink-0 text-[10px] px-1.5 py-0.5 rounded-full bg-slate-800 text-slate-500">
                                No signal
                              </span>
                            ) : previewData ? (
                              <span className="shrink-0 text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-900/60 text-emerald-400 font-medium">
                                Live
                              </span>
                            ) : null}
                          </div>
                          <p className="text-[10px] text-slate-500">
                            {cam.resolution} · {cam.fps}fps
                          </p>
                          <p className="text-[10px] mt-1 font-medium">
                            {selected
                              ? <span className="text-emerald-400">✓ Selected — click to deselect</span>
                              : <span className="text-slate-500">Click to add</span>}
                          </p>
                        </div>
                      </div>
                    </button>

                    {selected && isMulti && (
                      <div className="px-3 pb-3">
                        <input
                          type="text"
                          value={cameraPositions[cam.index] ?? DEFAULT_POSITIONS[selectedCameras.indexOf(cam.index)] ?? `Camera-${i + 1}`}
                          onChange={(e) =>
                            setCameraPositions((prev) => ({ ...prev, [cam.index]: e.target.value }))
                          }
                          placeholder="Position label (e.g. Front)"
                          onClick={(e) => e.stopPropagation()}
                          className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-emerald-500/50 transition"
                        />
                        <p className="text-[10px] text-slate-600 mt-1">Position label for this camera</p>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </>
        )}

        {/* IP Webcam phones */}
        <div className="mt-5 pt-5 border-t border-slate-700/50">
          <div className="flex items-center justify-between mb-3">
            <div>
              <p className="text-xs font-semibold text-slate-400 uppercase tracking-wide">
                IP Webcam Phones
              </p>
              <p className="text-[10px] text-slate-600 mt-0.5">
                Free Android app · same Wi-Fi network · laptop connects out to phone
              </p>
            </div>
          </div>
          {ipCameras.length > 0 && (
            <div className="space-y-3 mb-3">
              {ipCameras.map((cam, i) => {
                const testResult = streamTestResults[cam.id];
                return (
                  <div key={cam.id} className={`p-3 rounded-lg border transition-colors ${
                    testResult && testResult !== "testing"
                      ? (testResult as {ok:boolean}).ok
                        ? "bg-emerald-950/20 border-emerald-700/50"
                        : "bg-red-950/20 border-red-800/50"
                      : "bg-slate-800/50 border-slate-700"
                  }`}>
                    <div className="flex items-start gap-2">
                      <div className="flex-1 space-y-2">
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={cam.ip}
                            onChange={(e) => {
                              updateIpCamera(cam.id, "ip", e.target.value);
                              setStreamTestResults((prev) => { const n = {...prev}; delete n[cam.id]; return n; });
                            }}
                            placeholder="192.168.x.x  (shown in IP Webcam app)"
                            className="flex-1 bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-sm text-white font-mono focus:outline-none focus:ring-2 focus:ring-emerald-500/50 transition"
                          />
                          <button
                            onClick={() => testIpCamera(cam)}
                            disabled={!cam.ip.trim() || testResult === "testing"}
                            className="px-3 py-2 rounded-lg text-xs font-semibold transition shrink-0 disabled:opacity-40 disabled:cursor-not-allowed bg-slate-700 hover:bg-slate-600 text-slate-200"
                          >
                            {testResult === "testing" ? (
                              <span className="flex items-center gap-1.5">
                                <span className="w-3 h-3 border border-white/40 border-t-white rounded-full animate-spin inline-block" />
                                Testing…
                              </span>
                            ) : "Test"}
                          </button>
                        </div>
                        {testResult && testResult !== "testing" && (
                          <p className={`text-xs px-1 ${(testResult as {ok:boolean}).ok ? "text-emerald-400" : "text-red-400"}`}>
                            {(testResult as {ok:boolean;message:string}).ok ? "✓" : "✗"} {(testResult as {ok:boolean;message:string}).message}
                          </p>
                        )}
                        <input
                          type="text"
                          value={cam.position}
                          onChange={(e) => updateIpCamera(cam.id, "position", e.target.value)}
                          placeholder={`Position (e.g. ${DEFAULT_POSITIONS[selectedCameras.length + i] || "Left"})`}
                          className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-emerald-500/50 transition"
                        />
                      </div>
                      <button
                        onClick={() => removeIpCamera(cam.id)}
                        className="mt-1 w-8 h-8 shrink-0 flex items-center justify-center rounded-lg border border-slate-700 text-slate-400 hover:border-red-700 hover:text-red-400 transition"
                        aria-label="Remove IP camera"
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          <button
            onClick={addIpCamera}
            className="text-xs text-emerald-400 hover:text-emerald-300 transition font-medium"
          >
            + Add phone via IP Webcam
          </button>
        </div>
      </Card>
      ) : (
      <Card className="p-6">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
          4. Camera Positions
        </h2>
        <p className="text-xs text-slate-500 mb-4">
          One connection link will be generated per position below. Each link can be opened
          on a phone or laptop and calibrates independently with a ChArUco board.
        </p>
        <div className="space-y-2">
          {positions.map((pos, i) => (
            <div key={i} className="flex items-center gap-2">
              <input
                type="text"
                value={pos}
                onChange={(e) => updatePosition(i, e.target.value)}
                placeholder={`Camera ${i + 1} position`}
                className="flex-1 bg-slate-800 border border-slate-700 rounded-lg px-4 py-2.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-emerald-500/50 transition"
              />
              <button
                onClick={() => removePosition(i)}
                disabled={positions.length === 1}
                className="w-9 h-9 shrink-0 flex items-center justify-center rounded-lg border border-slate-700 text-slate-400 hover:border-red-700 hover:text-red-400 disabled:opacity-30 disabled:cursor-not-allowed transition"
                aria-label="Remove camera position"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
        <button
          onClick={addPosition}
          className="mt-3 text-xs text-emerald-400 hover:text-emerald-300 transition font-medium"
        >
          + Add camera
        </button>
      </Card>
      )}

      {/* Calibration toggle */}
      <Card className="p-4">
        <label className="flex items-start gap-3 cursor-pointer">
          <div className="relative mt-0.5 shrink-0">
            <input
              type="checkbox"
              checked={skipCalibration}
              onChange={(e) => setSkipCalibration(e.target.checked)}
              className="sr-only peer"
            />
            <div className="w-9 h-5 bg-slate-700 rounded-full peer-checked:bg-emerald-600 transition-colors" />
            <div className="absolute top-0.5 left-0.5 w-4 h-4 bg-white rounded-full transition-transform peer-checked:translate-x-4" />
          </div>
          <div>
            <p className="text-sm font-medium text-white">Skip calibration</p>
            <p className="text-xs text-slate-500 mt-0.5">
              {skipCalibration
                ? "Calibration will be skipped — suitable for single-camera testing."
                : "Calibration enabled — required for accurate 3D multi-camera reconstruction."}
            </p>
          </div>
        </label>
      </Card>

      {/* Error */}
      {error && (
        <div className="bg-red-950/30 border border-red-800/50 rounded-xl p-4">
          <div className="flex items-start gap-3">
            <span className="text-lg shrink-0">⚠️</span>
            <p className="text-sm text-red-400">{error}</p>
          </div>
        </div>
      )}

      {/* Success */}
      {result && (
        <div className="bg-emerald-950/30 border border-emerald-800/50 rounded-xl p-5">
          <div className="flex items-start gap-3">
            <span className="text-2xl shrink-0">✓</span>
            <div>
              <p className="text-sm font-semibold text-emerald-300">Session Created</p>
              <p className="text-xs text-emerald-400/70 mt-1">{result.message}</p>
              <p className="text-xs text-slate-500 mt-3">
                {captureMode === "remote" ? "Redirecting to camera setup…" : "Redirecting to live view…"}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Submit */}
      {(() => {
        const positionsInvalid = captureMode === "remote" && positions.map((p) => p.trim()).some((p) => !p);
        const totalLocalCameras = selectedCameras.length + ipCameras.length;
        const camerasInvalid = captureMode === "local" && !scanning && totalLocalCameras === 0;
        const ipInvalid = captureMode === "local" && ipCameras.some((c) => !c.ip.trim());
        const blocked = loading || !selectedAthlete || !selectedAssessment ||
          (captureMode === "local" && scanning) || positionsInvalid || camerasInvalid || ipInvalid;

        return (
          <button
            onClick={handleStart}
            disabled={blocked}
            className={`w-full py-4 rounded-xl text-base font-bold transition-all duration-300 ${
              blocked
                ? "bg-slate-800 text-slate-600 cursor-not-allowed border border-slate-700"
                : "bg-emerald-600 hover:bg-emerald-500 text-white shadow-lg shadow-emerald-900/30 hover:shadow-emerald-900/50 hover:-translate-y-0.5"
            }`}
          >
            {loading ? (
              <span className="flex items-center justify-center gap-2">
                <span className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                Creating Session…
              </span>
            ) : captureMode === "local" && scanning ? (
              "Detecting cameras…"
            ) : !selectedAthlete ? (
              "Select an athlete to continue"
            ) : !selectedAssessment ? (
              "Select an assessment to continue"
            ) : camerasInvalid ? (
              "No cameras selected"
            ) : positionsInvalid ? (
              "Name every camera position"
            ) : captureMode === "remote" ? (
              `◎ Create Session — ${athlete?.first_name || "Athlete"} · ${selectedAss?.assessment_name || "Assessment"} · ${positions.length} remote camera${positions.length !== 1 ? "s" : ""}`
            ) : (
              `◎ Start Session — ${athlete?.first_name || "Athlete"} · ${selectedAss?.assessment_name || "Assessment"} · ${totalLocalCameras} camera${totalLocalCameras !== 1 ? "s" : ""}`
            )}
          </button>
        );
      })()}
    </div>
  );
}

export default function NewSessionPage() {
  return (
    <Suspense>
      <NewSessionForm />
    </Suspense>
  );
}
