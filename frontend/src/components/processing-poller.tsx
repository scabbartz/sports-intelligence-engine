"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { getSession } from "@/lib/api";
import { Card } from "@/components/ui";

export default function ProcessingPoller({ sessionId }: { sessionId: string }) {
  const router = useRouter();

  useEffect(() => {
    const interval = setInterval(async () => {
      try {
        const session = await getSession(sessionId);
        if (session.status !== "PROCESSING") {
          router.refresh();
        }
      } catch {
        // Ignore transient errors and keep polling
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [sessionId, router]);

  return (
    <Card className="p-6">
      <div className="flex items-center gap-3">
        <span className="w-5 h-5 border-2 border-purple-400 border-t-transparent rounded-full animate-spin" />
        <div>
          <p className="text-sm font-semibold text-slate-200">Processing assessment…</p>
          <p className="text-xs text-slate-500 mt-0.5">
            Computing metrics and scores from the recorded session. This page will update automatically.
          </p>
        </div>
      </div>
    </Card>
  );
}
