"use client";

import { useEffect, useState } from "react";
import { listJobs, searchJobs, type Job } from "@/lib/api";

const FIELD =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900";

function salary(job: Job): string | null {
  if (job.salary_min == null && job.salary_max == null) return null;
  const cur = job.salary_currency ?? "";
  const fmt = (n: number) => Math.round(n).toLocaleString();
  if (job.salary_min && job.salary_max) return `${cur} ${fmt(job.salary_min)}–${fmt(job.salary_max)}`;
  return `${cur} ${fmt((job.salary_min ?? job.salary_max)!)}`;
}

export default function JobsPage() {
  const [keywords, setKeywords] = useState("");
  const [location, setLocation] = useState("");
  const [remote, setRemote] = useState(false);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    listJobs().then(setJobs).catch(() => {});
  }, []);

  async function runSearch(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNote(null);
    try {
      const res = await searchJobs({ keywords, location, remote, limit: 25 });
      setJobs(res.jobs);
      const usingMock = res.sources.includes("mock");
      setNote(
        `${res.after_dedup} results from ${res.sources.join(", ")} (${res.new} new)` +
          (usingMock ? " — demo data; add Adzuna keys for real listings." : ""),
      );
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Search failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Find jobs</h1>
        <p className="mt-1 text-sm text-slate-500">
          Search runs across active sources and routes by the location you enter.
        </p>
      </div>

      <form onSubmit={runSearch} className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1">
          <span className="text-xs font-medium text-slate-500">Role / keywords</span>
          <input
            className={FIELD}
            value={keywords}
            onChange={(e) => setKeywords(e.target.value)}
            placeholder="Backend Engineer"
            required
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs font-medium text-slate-500">Location</span>
          <input
            className={FIELD}
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            placeholder="Bengaluru"
          />
        </label>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={remote} onChange={(e) => setRemote(e.target.checked)} />
          Remote
        </label>
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50"
        >
          {busy ? "Searching…" : "Search"}
        </button>
      </form>

      {note && <p className="text-sm text-slate-500">{note}</p>}

      <ul className="space-y-3">
        {jobs.map((job) => (
          <li
            key={job.id}
            className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <a
                  href={job.url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="font-medium text-brand hover:underline"
                >
                  {job.title}
                </a>
                <p className="text-sm text-slate-500">
                  {job.company_name ?? "—"}
                  {job.location ? ` · ${job.location}` : ""}
                  {job.remote ? " · Remote" : ""}
                </p>
              </div>
              <div className="shrink-0 text-right text-xs text-slate-400">
                <span className="rounded-full bg-slate-100 px-2 py-0.5 dark:bg-slate-800">{job.source}</span>
                {salary(job) && <p className="mt-1">{salary(job)}</p>}
              </div>
            </div>
          </li>
        ))}
        {jobs.length === 0 && !busy && (
          <li className="text-sm text-slate-500">No jobs yet — run a search above.</li>
        )}
      </ul>
    </div>
  );
}
