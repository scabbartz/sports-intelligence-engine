import Link from "next/link";
import { getAthletes, getSessions, getAssessments } from "@/lib/api";
import { Card } from "@/components/ui";

export default async function DashboardPage() {
  const [athletes, sessions, assessments] = await Promise.all([
    getAthletes().catch(() => []),
    getSessions().catch(() => []),
    getAssessments().catch(() => []),
  ]);

  const activeSessions = sessions.filter((s) =>
    ["CREATED", "VALIDATED", "RECORDING", "PROCESSING"].includes(s.status)
  );
  const completedSessions = sessions.filter((s) => s.status === "COMPLETED");
  const activeAssessments = assessments.filter((a) => a.is_active);

  return (
    <div className="space-y-10">
      {/* Hero */}
      <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-slate-900 via-slate-900 to-emerald-950 border border-slate-800 p-8 md:p-12">
        <div className="absolute top-0 right-0 w-64 h-64 bg-emerald-500/5 rounded-full blur-3xl" />
        <div className="relative">
          <p className="text-emerald-400 text-sm font-medium tracking-wide uppercase mb-3">
            Khelo Tech
          </p>
          <h1 className="text-3xl md:text-4xl font-bold tracking-tight text-white mb-3">
            Sports Intelligence Engine
          </h1>
          <p className="text-slate-400 text-lg max-w-xl mb-6">
            Markerless motion capture assessment platform. Detect cameras, record
            sessions, and analyze athlete performance in real time.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link
              href="/sessions/new"
              className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white px-5 py-2.5 rounded-lg font-medium transition-all duration-200 shadow-lg shadow-emerald-900/20"
            >
              <span className="text-lg">◎</span>
              Start New Session
            </Link>
            <Link
              href="/athletes/new"
              className="inline-flex items-center gap-2 bg-slate-800 hover:bg-slate-700 text-slate-200 px-5 py-2.5 rounded-lg font-medium transition-all duration-200 border border-slate-700"
            >
              <span className="text-lg">▦</span>
              Add Athlete
            </Link>
          </div>
        </div>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        {[
          { label: "Athletes", value: athletes.length, href: "/athletes", icon: "▦", color: "text-blue-400" },
          { label: "Total Sessions", value: sessions.length, href: "/sessions", icon: "◎", color: "text-emerald-400" },
          { label: "Active", value: activeSessions.length, href: "/sessions", icon: "◉", color: "text-amber-400" },
          { label: "Assessments", value: activeAssessments.length, href: "/assessments", icon: "▣", color: "text-purple-400" },
          { label: "Completed", value: completedSessions.length, href: "/sessions", icon: "✓", color: "text-emerald-400" },
        ].map((stat) => (
          <Link
            key={stat.label}
            href={stat.href}
            className="bg-slate-900 border border-slate-800 rounded-xl p-4 hover:border-emerald-700 hover:bg-slate-800/50 transition-all duration-200 group"
          >
            <div className="flex items-center gap-2 mb-2">
              <span className={`text-sm ${stat.color}`}>{stat.icon}</span>
              <span className="text-xs text-slate-500 uppercase tracking-wide">{stat.label}</span>
            </div>
            <span className={`text-3xl font-bold ${stat.color} group-hover:scale-105 transition-transform inline-block`}>
              {stat.value}
            </span>
          </Link>
        ))}
      </div>

      {/* Two-column: recent athletes + recent sessions */}
      <div className="grid md:grid-cols-2 gap-6">
        {/* Recent Athletes */}
        <Card className="p-6">
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-lg font-semibold text-white">Recent Athletes</h2>
            <Link href="/athletes" className="text-sm text-emerald-400 hover:text-emerald-300 transition">
              View all →
            </Link>
          </div>
          {athletes.length === 0 ? (
            <div className="py-8 text-center">
              <p className="text-slate-500 text-sm mb-4">No athletes yet</p>
              <Link
                href="/athletes/new"
                className="text-sm text-emerald-400 hover:underline"
              >
                Register your first athlete
              </Link>
            </div>
          ) : (
            <div className="space-y-1">
              {athletes.slice(0, 5).map((a) => (
                <Link
                  key={a.athlete_id}
                  href={`/athletes/${a.athlete_id}`}
                  className="flex items-center justify-between py-3 px-3 rounded-lg hover:bg-slate-800/50 transition group"
                >
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-full bg-slate-800 flex items-center justify-center text-xs font-bold text-slate-400 group-hover:bg-emerald-900/50 group-hover:text-emerald-400 transition">
                      {a.first_name?.[0]}{a.last_name?.[0]}
                    </div>
                    <div>
                      <p className="text-sm font-medium text-slate-200">
                        {a.first_name} {a.last_name}
                      </p>
                      <p className="text-xs text-slate-500">{a.sport || "No sport"}</p>
                    </div>
                  </div>
                  <span className="text-xs text-slate-600">
                    {new Date(a.created_at).toLocaleDateString()}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </Card>

        {/* Recent Sessions */}
        <Card className="p-6">
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-lg font-semibold text-white">Recent Sessions</h2>
            <Link href="/sessions" className="text-sm text-emerald-400 hover:text-emerald-300 transition">
              View all →
            </Link>
          </div>
          {sessions.length === 0 ? (
            <div className="py-8 text-center">
              <p className="text-slate-500 text-sm mb-4">No sessions yet</p>
              <Link
                href="/sessions/new"
                className="text-sm text-emerald-400 hover:underline"
              >
                Start your first session
              </Link>
            </div>
          ) : (
            <div className="space-y-1">
              {sessions.slice(0, 5).map((s) => (
                <Link
                  key={s.session_id}
                  href={`/sessions/${s.session_id}`}
                  className="flex items-center justify-between py-3 px-3 rounded-lg hover:bg-slate-800/50 transition group"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="text-xs font-mono text-slate-600 truncate max-w-[100px]">
                      {s.session_id.slice(0, 8)}…
                    </span>
                    <span className="text-sm text-slate-300 truncate">
                      {s.athlete_name || "Unknown"}
                    </span>
                  </div>
                  <span
                    className={`shrink-0 text-xs px-2 py-0.5 rounded-full font-medium ${
                      s.status === "COMPLETED"
                        ? "bg-emerald-950 text-emerald-300"
                        : s.status === "FAILED" || s.status === "INVALID"
                        ? "bg-red-950 text-red-300"
                        : s.status === "RECORDING" || s.status === "PROCESSING"
                        ? "bg-amber-950 text-amber-300"
                        : "bg-slate-800 text-slate-400"
                    }`}
                  >
                    {s.status}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
