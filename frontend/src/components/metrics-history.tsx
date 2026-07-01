import { getLandmarkFrames } from "@/lib/api";
import { Card } from "@/components/ui";

const JOINT_COLORS: Record<string, string> = {
  knee_angle_left: "#34d399",
  knee_angle_right: "#34d399",
  hip_angle_left: "#60a5fa",
  hip_angle_right: "#60a5fa",
  trunk_angle: "#f59e0b",
};

const METRIC_LABELS: Record<string, string> = {
  knee_angle_left: "Knee L",
  knee_angle_right: "Knee R",
  hip_angle_left: "Hip L",
  hip_angle_right: "Hip R",
  trunk_angle: "Trunk",
};

export default async function MetricsHistory({ sessionId }: { sessionId: string }) {
  const frames = await getLandmarkFrames(sessionId).catch(() => []);

  if (frames.length === 0) return null;

  return (
    <Card className="p-6">
      <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wide mb-4">
        Recorded Metrics History ({frames.length} frames)
      </h2>
      <div className="max-h-64 overflow-y-auto font-mono text-xs space-y-1 pr-1">
        {frames.map((entry) => (
          <div key={entry.frame_number} className="flex flex-wrap gap-x-3 gap-y-0.5 text-slate-400 px-1">
            <span className="text-slate-600">
              #{entry.frame_number} · {new Date(entry.timestamp).toLocaleTimeString()}
            </span>
            {Object.entries(entry.metrics).map(([key, value]) => (
              <span key={key} style={{ color: JOINT_COLORS[key] || "#34d399" }}>
                {METRIC_LABELS[key] || key}: {value.toFixed(1)}°
              </span>
            ))}
          </div>
        ))}
      </div>
    </Card>
  );
}
