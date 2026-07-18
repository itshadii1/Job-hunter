"use client";

import { useEffect, useState } from "react";
import { listMatches, runMatch, saveApplication, type Match } from "@/lib/api";

function fitColor(score: number): string {
  if (score >= 70) return "bg-emerald-500";
  if (score >= 45) return "bg-amber-500";
  return "bg-slate-400";
}

function Chip({ label, tone }: { label: string; tone: "match" | "gap" }) {
  const cls =
    tone === "match"
      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
      : "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-300";
  return <span className={`rounded-full px-2 py-0.5 text-xs ${cls}`}>{label}</span>;
}

export default function MatchesPage() {
  const [matches, setMatches] = useState<Match[]>([]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [saved, setSaved] = useState<Record<number, boolean>>({});

  useEffect(() => {
    listMatches().then(setMatches).catch(() => {});
  }, []);

  async function save(jobId: number) {
    try {
      await saveApplication(jobId);
      setSaved((s) => ({ ...s, [jobId]: true }));
    } catch (e) {
      setNote(e instanceof Error ? e.message : "Could not save");
    }
  }

  async function run() {
    setBusy(true);
    setNote(null);
    try {
      const res = await runMatch();
      setMatches(res.matches);
      setNote(
        `${res.count} ranked · ${res.llm_used ? "Claude" : "heuristic"} reranker · ` +
          `$${res.budget_remaining_usd.toFixed(2)} AI budget left today`,
      );
    } catch (e) {
      setNote(e instanceof Error ? e.message : "Matching failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">Your matches</h1>
          <p className="mt-1 text-sm text-slate-500">
            Ranked by fit against your resume. Runs on free local embeddings; add an Anthropic key to
            upgrade the explanations.
          </p>
        </div>
        <button
          onClick={run}
          disabled={busy}
          className="shrink-0 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50"
        >
          {busy ? "Ranking…" : "Run matching"}
        </button>
      </div>

      {note && <p className="text-sm text-slate-500">{note}</p>}

      <ul className="space-y-3">
        {matches.map((m) => (
          <li key={m.job_id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <div className="flex items-start gap-4">
              <div className="flex w-14 shrink-0 flex-col items-center">
                <span className="text-xl font-bold tabular-nums">{m.fit_score}</span>
                <div className="mt-1 h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-700">
                  <div
                    className={`h-1.5 rounded-full ${fitColor(m.fit_score)}`}
                    style={{ width: `${m.fit_score}%` }}
                  />
                </div>
                <span className="mt-1 text-[10px] uppercase text-slate-400">fit</span>
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-3">
                  <a
                    href={m.job.url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="font-medium text-brand hover:underline"
                  >
                    {m.job.title}
                  </a>
                  <button
                    onClick={() => save(m.job_id)}
                    disabled={saved[m.job_id]}
                    className="shrink-0 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium hover:border-brand hover:text-brand disabled:opacity-50 dark:border-slate-700"
                  >
                    {saved[m.job_id] ? "✓ Saved" : "Save to tracker"}
                  </button>
                </div>
                <p className="text-sm text-slate-500">
                  {m.job.company_name ?? "—"}
                  {m.job.location ? ` · ${m.job.location}` : ""}
                  <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs dark:bg-slate-800">
                    {m.job.source}
                  </span>
                </p>
                {m.reasons && <p className="mt-2 text-sm">{m.reasons}</p>}
                {(m.matched_skills.length > 0 || m.skill_gaps.length > 0) && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {m.matched_skills.map((s) => (
                      <Chip key={`m-${s}`} label={s} tone="match" />
                    ))}
                    {m.skill_gaps.map((s) => (
                      <Chip key={`g-${s}`} label={`missing: ${s}`} tone="gap" />
                    ))}
                  </div>
                )}
              </div>
            </div>
          </li>
        ))}
        {matches.length === 0 && !busy && (
          <li className="text-sm text-slate-500">
            No matches yet. Search some jobs, then click “Run matching”.
          </li>
        )}
      </ul>
    </div>
  );
}
