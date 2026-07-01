import Link from "next/link";
import { getSessions } from "@/lib/api";
import { PageHeader, Card, StatusBadge, EmptyState } from "@/components/ui";

export default async function SessionsPage() {
  const sessions = await getSessions().catch(() => []);

  const activeCount = sessions.filter((s) =>
    ["CREATED", "VALIDATED", "RECORDING", "PROCESSING"].includes(s.status)
  ).length;

  return (
    <div>
      <PageHeader
        title="Sessions"
        subtitle={`${sessions.length} total · ${activeCount} active`}
        action={
          <Link
            href="/sessions/new"
            className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white px-4 py-2 rounded-lg text-sm font-medium transition shadow-lg shadow-emerald-900/20"
          >
            <span>◎</span> New Session
          </Link>
        }
      />

      {sessions.length === 0 ? (
        <EmptyState
          icon="◎"
          title="No sessions yet"
          description="Start an assessment session to capture athlete performance data with markerless motion tracking."
          action={
            <Link
              href="/sessions/new"
              className="bg-emerald-600 hover:bg-emerald-500 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition"
            >
              Start First Session
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {sessions.map((s) => (
            <Link
              key={s.session_id}
              href={`/sessions/${s.session_id}`}
              className="block group"
            >
              <Card hover className="p-4 sm:p-5">
                <div className="flex flex-col sm:flex-row sm:items-center gap-3">
                  {/* Left: session info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-3 mb-1.5">
                      <span className="text-xs font-mono text-slate-500 bg-slate-800 px-2 py-0.5 rounded">
                        {s.session_id.slice(0, 8)}…
                      </span>
                      <StatusBadge status={s.status} />
                    </div>
                    <p className="text-sm text-white font-medium truncate">
                      {s.assessment_name || s.assessment_type}
                    </p>
                    <p className="text-xs text-slate-500 mt-1">
                      {s.athlete_name || "Unknown athlete"}{" "}
                      · {new Date(s.created_at).toLocaleDateString()}
                    </p>
                  </div>

                  {/* Right: quick stats */}
                  <div className="flex items-center gap-4 text-xs text-slate-500 shrink-0">
                    <span className="text-slate-400 group-hover:text-emerald-400 transition">
                      View →
                    </span>
                  </div>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
