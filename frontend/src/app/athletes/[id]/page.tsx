import { getAthlete } from "@/lib/api";
import Link from "next/link";
import { Card, MetricCard, StatusBadge } from "@/components/ui";

export default async function AthleteDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const athlete = await getAthlete(id).catch(() => null);

  if (!athlete) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-center">
        <span className="text-5xl mb-4 opacity-30">▦</span>
        <h1 className="text-xl font-bold text-slate-400 mb-2">Athlete not found</h1>
        <p className="text-sm text-slate-600 mb-6">This athlete may have been removed or the ID is invalid.</p>
        <Link href="/athletes" className="text-emerald-400 hover:underline text-sm font-medium">
          ← Back to athletes
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-sm text-slate-500">
        <Link href="/athletes" className="hover:text-slate-300 transition">Athletes</Link>
        <span>/</span>
        <span className="text-slate-300">{athlete.first_name} {athlete.last_name}</span>
      </div>

      {/* Profile header */}
      <Card className="p-6 md:p-8">
        <div className="flex flex-col sm:flex-row sm:items-center gap-5">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-emerald-500/20 to-blue-500/20 flex items-center justify-center text-emerald-400 text-2xl font-bold ring-1 ring-emerald-500/30 shrink-0">
            {athlete.first_name?.[0]}{athlete.last_name?.[0]}
          </div>
          <div className="flex-1">
            <h1 className="text-2xl font-bold text-white">
              {athlete.first_name} {athlete.last_name}
            </h1>
            <div className="flex flex-wrap items-center gap-3 mt-2">
              <span className="text-sm text-slate-400">{athlete.sport || "No sport"}</span>
              <span className="text-slate-700">·</span>
              <span className="text-sm text-slate-500">{athlete.gender || "—"}</span>
              <span className="text-slate-700">·</span>
              <span className="text-xs font-mono text-slate-600">{athlete.athlete_id.slice(0, 12)}…</span>
            </div>
          </div>
          <Link
            href={`/sessions/new?athlete_id=${athlete.athlete_id}`}
            className="shrink-0 inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition shadow-lg shadow-emerald-900/20"
          >
            <span>◎</span> New Session
          </Link>
        </div>
      </Card>

      {/* Details grid */}
      <Card className="p-6">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
          Athlete Details
        </h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <MetricCard label="Athlete ID" value={athlete.athlete_id.slice(0, 8) + "…"} />
          <MetricCard label="Gender" value={athlete.gender || "—"} />
          <MetricCard
            label="Date of Birth"
            value={
              athlete.date_of_birth
                ? new Date(athlete.date_of_birth).toLocaleDateString()
                : "—"
            }
          />
          <MetricCard
            label="Registered"
            value={new Date(athlete.created_at).toLocaleDateString()}
          />
        </div>
      </Card>

      {/* Quick actions */}
      <Card className="p-6">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
          Quick Actions
        </h2>
        <div className="flex flex-wrap gap-3">
          <Link
            href={`/sessions/new?athlete_id=${athlete.athlete_id}`}
            className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition"
          >
            ◎ Start Assessment Session
          </Link>
          <Link
            href={`/sessions/new?athlete_id=${athlete.athlete_id}`}
            className="inline-flex items-center gap-2 bg-slate-800 hover:bg-slate-700 text-slate-300 px-5 py-2.5 rounded-lg text-sm font-medium transition border border-slate-700"
          >
            ▣ View Sessions
          </Link>
        </div>
      </Card>
    </div>
  );
}
