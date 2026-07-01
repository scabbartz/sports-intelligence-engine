export function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    CREATED: "bg-slate-800 text-slate-300 border-slate-700",
    VALIDATED: "bg-blue-950 text-blue-300 border-blue-800",
    RECORDING: "bg-amber-950 text-amber-300 border-amber-800",
    PROCESSING: "bg-purple-950 text-purple-300 border-purple-800",
    COMPLETED: "bg-emerald-950 text-emerald-300 border-emerald-800",
    FAILED: "bg-red-950 text-red-300 border-red-800",
    INVALID: "bg-red-950 text-red-300 border-red-800",
    // Camera connection_status values
    PENDING: "bg-slate-800 text-slate-400 border-slate-700",
    CONNECTED: "bg-blue-950 text-blue-300 border-blue-800",
    CALIBRATING: "bg-amber-950 text-amber-300 border-amber-800",
    CALIBRATED: "bg-emerald-950 text-emerald-300 border-emerald-800",
    CALIBRATING_EXTRINSIC: "bg-amber-950 text-amber-300 border-amber-800",
    DONE: "bg-slate-800 text-slate-300 border-slate-700",
    EXPIRED: "bg-slate-800 text-slate-500 border-slate-700",
  };

  const dots: Record<string, string> = {
    CREATED: "bg-slate-400",
    VALIDATED: "bg-blue-400",
    RECORDING: "bg-amber-400 animate-pulse",
    PROCESSING: "bg-purple-400 animate-pulse",
    COMPLETED: "bg-emerald-400",
    FAILED: "bg-red-400",
    INVALID: "bg-red-400",
    // Camera connection_status values
    PENDING: "bg-slate-500",
    CONNECTED: "bg-blue-400",
    CALIBRATING: "bg-amber-400 animate-pulse",
    CALIBRATED: "bg-emerald-400",
    CALIBRATING_EXTRINSIC: "bg-amber-400 animate-pulse",
    DONE: "bg-slate-400",
    EXPIRED: "bg-slate-600",
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full border ${
        colors[status] || "bg-slate-800 text-slate-400 border-slate-700"
      }`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${dots[status] || "bg-slate-500"}`} />
      {status}
    </span>
  );
}

export function PageHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4 mb-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">{title}</h1>
        {subtitle && <p className="text-sm text-slate-400 mt-1.5">{subtitle}</p>}
      </div>
      {action && <div>{action}</div>}
    </div>
  );
}

export function EmptyState({
  icon = "📭",
  title,
  description,
  action,
}: {
  icon?: string;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-16 px-4 text-center">
      <span className="text-4xl mb-4 opacity-50">{icon}</span>
      <h3 className="text-lg font-semibold text-slate-300 mb-2">{title}</h3>
      <p className="text-sm text-slate-500 max-w-md mb-6">{description}</p>
      {action}
    </div>
  );
}

export function Card({
  children,
  className = "",
  hover = false,
}: {
  children: React.ReactNode;
  className?: string;
  hover?: boolean;
}) {
  return (
    <div
      className={`bg-slate-900 border border-slate-800 rounded-xl ${
        hover ? "hover:border-emerald-700 hover:bg-slate-900/80 transition-all duration-200" : ""
      } ${className}`}
    >
      {children}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div className={`animate-pulse bg-slate-800 rounded-lg ${className}`} />
  );
}

export function MetricCard({
  label,
  value,
  unit,
}: {
  label: string;
  value: string | number;
  unit?: string;
}) {
  return (
    <div className="bg-slate-800/50 rounded-lg p-4">
      <p className="text-xs text-slate-500 uppercase tracking-wider mb-1">{label}</p>
      <div className="flex items-baseline gap-1">
        <span className="text-2xl font-bold text-white">{value}</span>
        {unit && <span className="text-sm text-slate-500">{unit}</span>}
      </div>
    </div>
  );
}
