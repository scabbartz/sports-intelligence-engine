"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { generateReport } from "@/lib/api";

export default function GenerateReportButton({ sessionId }: { sessionId: string }) {
  const router = useRouter();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleGenerate = async () => {
    setLoading(true);
    setError("");
    try {
      await generateReport(sessionId);
      router.refresh();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to generate report");
    }
    setLoading(false);
  };

  return (
    <div>
      <button
        onClick={handleGenerate}
        disabled={loading}
        className={`inline-flex items-center gap-2 px-5 py-2.5 rounded-lg text-sm font-medium transition ${
          loading
            ? "bg-emerald-900 text-emerald-400 cursor-wait"
            : "bg-emerald-600 hover:bg-emerald-500 text-white"
        }`}
      >
        {loading ? (
          <>
            <span className="w-4 h-4 border-2 border-emerald-300 border-t-transparent rounded-full animate-spin" />
            Generating…
          </>
        ) : (
          <>📄 Generate Report</>
        )}
      </button>
      {error && <p className="text-sm text-red-400 mt-2">{error}</p>}
    </div>
  );
}
