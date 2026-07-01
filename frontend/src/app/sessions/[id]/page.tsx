import { getSession, getSessionCameras, getReport } from "@/lib/api";
import Link from "next/link";
import { Card, StatusBadge, MetricCard } from "@/components/ui";
import LiveSessionViewport from "@/components/live-viewport";
import ProcessingPoller from "@/components/processing-poller";
import GenerateReportButton from "@/components/generate-report-button";
import MetricsHistory from "@/components/metrics-history";

export default async function SessionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const session = await getSession(id).catch(() => null);
  const cameras = await getSessionCameras(id).catch(() => []);
  const report = await getReport(id).catch(() => null);

  if (!session) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-center">
        <span className="text-5xl mb-4 opacity-30">◎</span>
        <h1 className="text-xl font-bold text-slate-400 mb-2">Session not found</h1>
        <p className="text-sm text-slate-600 mb-6">This session may have been removed or the ID is invalid.</p>
        <Link href="/sessions" className="text-emerald-400 hover:underline text-sm font-medium">
          ← Back to sessions
        </Link>
      </div>
    );
  }

  const isLive = ["CREATED", "VALIDATED", "RECORDING"].includes(session.status);

  return (
    <div className="space-y-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Link href="/sessions" className="hover:text-slate-300 transition">Sessions</Link>
        <span>/</span>
        <span className="text-slate-300 font-mono text-xs">{session.session_id.slice(0, 12)}…</span>
      </div>

      {/* ── LIVE VIEWPORT (only while the session can still record) ── */}
      {isLive ? (
        <LiveSessionViewport sessionId={id} />
      ) : session.status === "PROCESSING" ? (
        <ProcessingPoller sessionId={id} />
      ) : null}

      {/* Session info bar */}
      <Card className="p-4 sm:p-5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <span className="text-xs font-mono text-slate-500 bg-slate-800 px-2 py-1 rounded shrink-0">
              {session.session_id.slice(0, 8)}…
            </span>
            <StatusBadge status={session.status} />
            <span className="text-sm text-slate-400 truncate">
              {session.assessment_name || session.assessment_type}
            </span>
          </div>
          <div className="flex items-center gap-3 text-sm">
            {session.athlete_name ? (
              <Link
                href={`/athletes/${session.athlete_id}`}
                className="text-emerald-400 hover:underline font-medium"
              >
                {session.athlete_name}
              </Link>
            ) : (
              <span className="text-slate-500">{session.athlete_id}</span>
            )}
            <span className="text-slate-700">·</span>
            <span className="text-slate-500 text-xs">
              {new Date(session.created_at).toLocaleString()}
            </span>
          </div>
        </div>
      </Card>

      {/* Stats row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <MetricCard label="Status" value={session.status} />
        <MetricCard label="Cameras" value={cameras.length} />
        <MetricCard label="Calibration" value={session.calibration_status || "—"} />
        <MetricCard label="Processing" value={session.processing_status || "—"} />
      </div>

      {/* Metrics */}
      {session.metrics && session.metrics.length > 0 && (
        <Card className="p-6">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
            Computed Metrics
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {session.metrics.map((m, i) => (
              <div key={i} className="bg-slate-800/50 rounded-lg p-4">
                <p className="text-xs text-slate-500 uppercase tracking-wide mb-1">
                  {m.metric_name}
                </p>
                <p className={`text-2xl font-bold ${m.metric_value !== null ? "text-emerald-400" : "text-slate-500"}`}>
                  {m.metric_value !== null ? m.metric_value.toFixed(1) : "—"}
                </p>
                <p className="text-xs text-slate-500 mt-0.5">
                  {m.metric_value !== null ? m.unit : m.status}
                </p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Recorded per-frame metrics history (non-live sessions only) */}
      {!isLive && <MetricsHistory sessionId={id} />}

      {/* Scores */}
      {session.scores && session.scores.length > 0 && (
        <Card className="p-6">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
            Scores
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {session.scores.map((s, i) => (
              <div key={i} className="bg-slate-800/50 rounded-lg p-4">
                <p className="text-xs text-slate-500 uppercase tracking-wide mb-1">
                  {s.score_name}
                </p>
                {s.score_value !== null ? (
                  <>
                    <p className="text-2xl font-bold text-emerald-400">
                      {s.score_value.toFixed(1)}%
                    </p>
                    <div className="mt-2 w-full bg-slate-700 rounded-full h-1.5">
                      <div
                        className="bg-emerald-500 h-1.5 rounded-full"
                        style={{ width: `${Math.min(s.score_value, 100)}%` }}
                      />
                    </div>
                  </>
                ) : (
                  <p className="text-2xl font-bold text-slate-500">
                    {s.status || "—"}
                  </p>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Cameras */}
      {cameras.length > 0 && (
        <Card className="p-6">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
            Configured Cameras
          </h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {cameras.map((c) => (
              <div key={c.camera_id} className="bg-slate-800/50 rounded-lg p-4">
                <div className="flex items-center gap-2 mb-2">
                  <span className="w-2 h-2 rounded-full bg-emerald-400" />
                  <span className="text-sm font-medium text-white">
                    {c.camera_name}
                  </span>
                </div>
                <p className="text-xs text-slate-500">
                  {c.resolution} @ {c.fps}fps
                </p>
                <span className="inline-block mt-2 text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-400">
                  {c.position}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Report */}
      {report ? (
        <Card className="p-6">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
            Report
          </h2>
          <a
            href={report.pdf_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition"
          >
            <span>📄</span> View PDF Report
          </a>
        </Card>
      ) : session.status === "COMPLETED" ? (
        <Card className="p-6">
          <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
            Report
          </h2>
          <GenerateReportButton sessionId={id} />
        </Card>
      ) : null}

      {/* Empty state */}
      {(!session.metrics || session.metrics.length === 0) &&
        (!session.scores || session.scores.length === 0) &&
        cameras.length === 0 &&
        !report && (
          <Card className="p-8 text-center">
            <span className="text-3xl opacity-30">◎</span>
            <p className="text-slate-500 text-sm mt-3">
              No computed data yet. Use the controls above to calibrate and record.
            </p>
          </Card>
        )}
    </div>
  );
}
