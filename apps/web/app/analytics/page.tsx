"use client";

import { useEffect, useState } from "react";
import { getFunnel, type Funnel } from "@/lib/api";

const STAGES: { key: string; label: string; color: string }[] = [
  { key: "saved", label: "Saved", color: "bg-slate-400" },
  { key: "applied", label: "Applied", color: "bg-sky-500" },
  { key: "interviewing", label: "Interviewing", color: "bg-violet-500" },
  { key: "offer", label: "Offer", color: "bg-emerald-500" },
  { key: "rejected", label: "Rejected", color: "bg-rose-500" },
  { key: "closed", label: "Closed", color: "bg-slate-500" },
];

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <p className="text-xs uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-1 text-2xl font-bold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export default function AnalyticsPage() {
  const [f, setF] = useState<Funnel | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getFunnel()
      .then(setF)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  const maxCount = f ? Math.max(1, ...STAGES.map((s) => f.by_status[s.key] ?? 0)) : 1;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Analytics</h1>
        <p className="mt-1 text-sm text-slate-500">
          Your application funnel and response rates, computed from the tracker. Rates are relative to
          applications you actually submitted (left “Saved”).
        </p>
      </div>

      {error && <p className="text-sm text-rose-500">{error}</p>}

      {f && f.total === 0 && (
        <p className="text-sm text-slate-500">
          No applications tracked yet. Save some jobs in the{" "}
          <a href="/tracker" className="text-brand hover:underline">
            Tracker
          </a>{" "}
          to see your funnel.
        </p>
      )}

      {f && f.total > 0 && (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Tile label="Tracked" value={String(f.total)} hint={`${f.submitted} submitted`} />
            <Tile label="Response rate" value={`${f.response_rate}%`} hint={`${f.responses} replied`} />
            <Tile label="Interview rate" value={`${f.interview_rate}%`} hint={`${f.interviews} interviews`} />
            <Tile label="Offer rate" value={`${f.offer_rate}%`} hint={`${f.offers} offers`} />
          </div>

          <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <h2 className="mb-3 text-sm font-semibold">Pipeline by stage</h2>
            <ul className="space-y-2">
              {STAGES.map((s) => {
                const n = f.by_status[s.key] ?? 0;
                return (
                  <li key={s.key} className="flex items-center gap-3 text-sm">
                    <span className="w-24 shrink-0 text-slate-500">{s.label}</span>
                    <div className="h-5 flex-1 rounded bg-slate-100 dark:bg-slate-800">
                      <div
                        className={`flex h-5 items-center rounded ${s.color} px-2 text-xs font-medium text-white`}
                        style={{ width: `${Math.max((n / maxCount) * 100, n > 0 ? 8 : 0)}%` }}
                      >
                        {n > 0 ? n : ""}
                      </div>
                    </div>
                    {n === 0 && <span className="w-6 text-xs text-slate-400">0</span>}
                  </li>
                );
              })}
            </ul>
          </div>

          <p className="text-xs text-slate-500">
            {f.docs_generated} tailored document{f.docs_generated === 1 ? "" : "s"} generated across
            your applications.
          </p>
        </>
      )}
    </div>
  );
}
