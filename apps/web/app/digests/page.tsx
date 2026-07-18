"use client";

import { useEffect, useState } from "react";
import { listDigests, runDigests, type Digest } from "@/lib/api";

function fitColor(score: number): string {
  if (score >= 70) return "text-emerald-600 dark:text-emerald-400";
  if (score >= 45) return "text-amber-600 dark:text-amber-400";
  return "text-slate-500";
}

export default function DigestsPage() {
  const [digests, setDigests] = useState<Digest[]>([]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  function reload() {
    listDigests().then(setDigests).catch(() => {});
  }
  useEffect(reload, []);

  async function runAll() {
    setBusy(true);
    setNote(null);
    try {
      const res = await runDigests();
      setNote(
        res.ran === 0
          ? "No saved searches to run — create one in the Searches tab."
          : `Ran ${res.ran} search${res.ran === 1 ? "" : "es"} · ${res.total_new_items} new high-fit jobs.`,
      );
      reload();
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Run failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Digests</h1>
          <p className="mt-1 text-sm text-slate-500">
            Your morning briefings: new high-fit jobs since each search last ran. Scoring uses the
            free local funnel by default. Schedule the digest worker to get these without opening the
            app.
          </p>
        </div>
        <button
          onClick={runAll}
          disabled={busy}
          className="shrink-0 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50"
        >
          {busy ? "Running…" : "Run all now"}
        </button>
      </div>

      {note && <p className="text-sm text-slate-500">{note}</p>}

      <ul className="space-y-4">
        {digests.map((d) => (
          <li key={d.id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <div className="flex items-center justify-between gap-3">
              <h2 className="font-medium">{d.title}</h2>
              <span className="text-xs text-slate-400">
                {d.created_at ? new Date(d.created_at).toLocaleString() : ""}
                {d.emailed ? " · emailed" : ""}
              </span>
            </div>
            {d.items.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">No new high-fit jobs this run.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {d.items.map((it) => (
                  <li key={it.job_id} className="flex items-start gap-3 text-sm">
                    <span className={`w-8 shrink-0 text-right font-bold tabular-nums ${fitColor(it.fit_score)}`}>
                      {it.fit_score}
                    </span>
                    <div className="min-w-0">
                      <a
                        href={it.url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="font-medium text-brand hover:underline"
                      >
                        {it.title}
                      </a>
                      <span className="text-slate-500">
                        {" "}
                        — {it.company ?? "—"}
                        {it.location ? ` · ${it.location}` : ""}
                        <span className="ml-2 rounded-full bg-slate-100 px-1.5 py-0.5 text-xs dark:bg-slate-800">
                          {it.source}
                        </span>
                      </span>
                      {it.reasons && <p className="text-xs text-slate-500">{it.reasons}</p>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
        {digests.length === 0 && !busy && (
          <li className="text-sm text-slate-500">
            No digests yet. Create a saved search, then “Run all now”.
          </li>
        )}
      </ul>
    </div>
  );
}
