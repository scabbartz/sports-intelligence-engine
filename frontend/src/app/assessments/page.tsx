import { getAssessments } from "@/lib/api";
import { PageHeader, Card, EmptyState } from "@/components/ui";

const assessmentIcons: Record<string, string> = {
  squat_assessment: "🦵",
  balance_assessment: "⚖️",
  vertical_jump: "⬆️",
  sprint: "🏃",
  agility_t_test: "↗️",
  single_leg_squat: "🦿",
  canoe_v1: "🛶",
};

export default async function AssessmentsPage() {
  const assessments = await getAssessments().catch(() => []);

  const active = assessments.filter((a) => a.is_active);
  const inactive = assessments.filter((a) => !a.is_active);

  return (
    <div>
      <PageHeader
        title="Assessment Library"
        subtitle={`${active.length} active · ${inactive.length} inactive`}
      />

      {assessments.length === 0 ? (
        <EmptyState
          icon="▣"
          title="No assessments configured"
          description="Assessment types will appear here once the database is seeded."
        />
      ) : (
        <div className="space-y-8">
          {/* Active */}
          <div>
            <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
              Active Assessments
            </h2>
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {active.map((a) => (
                <Card key={a.assessment_id} className="p-5">
                  <div className="flex items-start justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <span className="text-2xl">
                        {assessmentIcons[a.assessment_id] || "▣"}
                      </span>
                      <h3 className="font-semibold text-white">{a.assessment_name}</h3>
                    </div>
                    <span className="text-[10px] bg-emerald-950 text-emerald-400 px-2 py-0.5 rounded-full font-medium">
                      Active
                    </span>
                  </div>
                  <p className="text-sm text-slate-400 mb-4 leading-relaxed">
                    {a.description}
                  </p>
                  <div className="flex items-center justify-between pt-3 border-t border-slate-800">
                    <span className="text-xs text-slate-500">
                      Min {a.minimum_cameras} camera{a.minimum_cameras !== 1 ? "s" : ""}
                    </span>
                    <span className="text-[10px] font-mono text-slate-600">
                      {a.assessment_id}
                    </span>
                  </div>
                </Card>
              ))}
            </div>
          </div>

          {/* Inactive */}
          {inactive.length > 0 && (
            <div>
              <h2 className="text-sm font-semibold text-slate-500 uppercase tracking-wide mb-4">
                Inactive
              </h2>
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4 opacity-60">
                {inactive.map((a) => (
                  <Card key={a.assessment_id} className="p-5">
                    <div className="flex items-start justify-between mb-3">
                      <h3 className="font-semibold text-slate-400">{a.assessment_name}</h3>
                      <span className="text-[10px] bg-slate-800 text-slate-500 px-2 py-0.5 rounded-full font-medium">
                        Inactive
                      </span>
                    </div>
                    <p className="text-sm text-slate-600 mb-4">{a.description}</p>
                    <div className="flex items-center justify-between pt-3 border-t border-slate-800/50">
                      <span className="text-xs text-slate-600">
                        Min {a.minimum_cameras} cameras
                      </span>
                      <span className="text-[10px] font-mono text-slate-700">
                        {a.assessment_id}
                      </span>
                    </div>
                  </Card>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
