import Link from "next/link";
import { Card } from "@/components/ui";

export default function CamerasPage() {
  return (
    <div className="max-w-2xl mx-auto">
      <div className="mb-8">
        <h1 className="text-2xl font-bold tracking-tight text-white">Remote Multi-Camera</h1>
        <p className="text-sm text-slate-400 mt-1.5">
          Generate connection links for phones and laptops on the same Wi-Fi network.
        </p>
      </div>

      <Card className="p-8 flex flex-col items-center text-center gap-4">
        <div className="w-14 h-14 rounded-xl bg-slate-800 flex items-center justify-center text-2xl">
          ⊡
        </div>
        <div>
          <p className="text-base font-semibold text-white">Coming soon</p>
          <p className="text-sm text-slate-400 mt-1.5 max-w-sm">
            Standalone remote camera management is being built here. For now, use the
            Remote multi-camera option when starting a new session.
          </p>
        </div>
        <Link
          href="/sessions/new"
          className="mt-2 inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-500 text-white text-sm font-semibold px-5 py-2.5 rounded-lg transition"
        >
          Start a session with remote cameras →
        </Link>
      </Card>
    </div>
  );
}
