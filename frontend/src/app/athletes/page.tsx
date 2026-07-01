import Link from "next/link";
import { getAthletes } from "@/lib/api";
import { PageHeader, Card, EmptyState } from "@/components/ui";

export default async function AthletesPage() {
  const athletes = await getAthletes().catch(() => []);

  return (
    <div>
      <PageHeader
        title="Athletes"
        subtitle={`${athletes.length} athlete${athletes.length !== 1 ? "s" : ""} registered`}
        action={
          <Link
            href="/athletes/new"
            className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white px-4 py-2 rounded-lg text-sm font-medium transition shadow-lg shadow-emerald-900/20"
          >
            <span>+</span> New Athlete
          </Link>
        }
      />

      {athletes.length === 0 ? (
        <EmptyState
          icon="▦"
          title="No athletes yet"
          description="Register your first athlete to start running motion capture assessments."
          action={
            <Link
              href="/athletes/new"
              className="bg-emerald-600 hover:bg-emerald-500 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition"
            >
              Register Athlete
            </Link>
          }
        />
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {athletes.map((a) => (
            <Link
              key={a.athlete_id}
              href={`/athletes/${a.athlete_id}`}
              className="group"
            >
              <Card hover className="p-5 h-full flex flex-col">
                {/* Avatar + Name */}
                <div className="flex items-center gap-3 mb-4">
                  <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-emerald-900/50 to-blue-900/50 flex items-center justify-center text-emerald-400 font-bold text-sm ring-1 ring-emerald-500/20 group-hover:ring-emerald-500/40 transition">
                    {a.first_name?.[0]}{a.last_name?.[0]}
                  </div>
                  <div className="min-w-0">
                    <p className="font-semibold text-white text-sm truncate">
                      {a.first_name} {a.last_name}
                    </p>
                    <p className="text-xs text-slate-500">{a.sport || "Unassigned"}</p>
                  </div>
                </div>

                {/* Meta grid */}
                <div className="grid grid-cols-2 gap-2 mb-4">
                  <div>
                    <p className="text-[10px] text-slate-500 uppercase tracking-wide">Gender</p>
                    <p className="text-xs text-slate-300">{a.gender || "—"}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-500 uppercase tracking-wide">DOB</p>
                    <p className="text-xs text-slate-300">
                      {a.date_of_birth
                        ? new Date(a.date_of_birth).toLocaleDateString()
                        : "—"}
                    </p>
                  </div>
                </div>

                {/* Quick action */}
                <div className="mt-auto pt-3 border-t border-slate-800 flex items-center justify-between">
                  <span className="text-[10px] text-slate-600">
                    ID: {a.athlete_id.slice(0, 10)}…
                  </span>
                  <span className="text-xs text-emerald-500 group-hover:text-emerald-400 transition font-medium">
                    View Profile →
                  </span>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
