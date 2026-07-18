"use client";

import { useEffect, useState } from "react";
import {
  APPLICATION_STATUSES,
  deleteApplication,
  generateDoc,
  getBoard,
  updateApplication,
  type Application,
  type ApplicationStatus,
  type BoardResponse,
  type DocKind,
  type GeneratedDoc,
} from "@/lib/api";

const STATUS_LABEL: Record<ApplicationStatus, string> = {
  saved: "Saved",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  rejected: "Rejected",
  closed: "Closed",
};

const STATUS_ACCENT: Record<ApplicationStatus, string> = {
  saved: "border-t-slate-400",
  applied: "border-t-sky-500",
  interviewing: "border-t-violet-500",
  offer: "border-t-emerald-500",
  rejected: "border-t-rose-500",
  closed: "border-t-slate-500",
};

const DOC_LABELS: Record<string, string> = {
  resume: "Résumé",
  cover_letter: "Cover letter",
  company_brief: "Company brief",
  interview_questions: "Likely questions",
};

function DocView({ doc }: { doc: GeneratedDoc }) {
  const label = DOC_LABELS[doc.kind] ?? doc.kind;
  return (
    <details className="rounded-md bg-slate-50 p-2 text-xs dark:bg-slate-800/60">
      <summary className="cursor-pointer select-none font-medium">
        {label}
        {doc.ats_score != null && (
          <span className="ml-2 rounded-full bg-slate-200 px-1.5 py-0.5 text-[10px] dark:bg-slate-700">
            ATS {doc.ats_score}
          </span>
        )}
        <span className="ml-2 text-[10px] text-slate-400">{doc.model}</span>
      </summary>
      <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap font-sans text-[11px] leading-relaxed">
        {doc.content}
      </pre>
    </details>
  );
}

function Card({
  app,
  onChange,
  onRemove,
}: {
  app: Application;
  onChange: (a: Application) => void;
  onRemove: (id: number) => void;
}) {
  const [open, setOpen] = useState(false);
  const [notes, setNotes] = useState(app.notes ?? "");
  const [genBusy, setGenBusy] = useState<DocKind | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function move(status: ApplicationStatus) {
    try {
      onChange(await updateApplication(app.id, { status }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Update failed");
    }
  }

  async function saveNotes() {
    if (notes === (app.notes ?? "")) return;
    try {
      onChange(await updateApplication(app.id, { notes }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Update failed");
    }
  }

  async function gen(kind: DocKind) {
    setGenBusy(kind);
    setErr(null);
    try {
      const doc = await generateDoc(app.id, kind);
      onChange({ ...app, docs: [doc, ...app.docs] });
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Generation failed");
    } finally {
      setGenBusy(null);
    }
  }

  async function remove() {
    try {
      await deleteApplication(app.id);
      onRemove(app.id);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Delete failed");
    }
  }

  return (
    <li className="rounded-lg border border-slate-200 bg-white p-3 text-sm shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-start justify-between gap-2">
        <a
          href={app.job.url}
          target="_blank"
          rel="noreferrer noopener"
          className="font-medium leading-snug text-brand hover:underline"
        >
          {app.job.title}
        </a>
        <button
          onClick={remove}
          title="Remove from tracker"
          className="shrink-0 text-slate-300 hover:text-rose-500"
        >
          ✕
        </button>
      </div>
      <p className="mt-0.5 text-xs text-slate-500">
        {app.job.company_name ?? "—"}
        {app.job.location ? ` · ${app.job.location}` : ""}
      </p>

      <div className="mt-2 flex items-center gap-2">
        <select
          value={app.status}
          onChange={(e) => move(e.target.value as ApplicationStatus)}
          className="rounded border border-slate-300 bg-transparent px-1.5 py-1 text-xs dark:border-slate-700"
        >
          {APPLICATION_STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABEL[s]}
            </option>
          ))}
        </select>
        <button
          onClick={() => setOpen((o) => !o)}
          className="text-xs text-slate-500 hover:text-brand"
        >
          {open ? "Hide" : "Details"}
          {app.docs.length > 0 ? ` · ${app.docs.length} doc${app.docs.length > 1 ? "s" : ""}` : ""}
        </button>
      </div>

      {open && (
        <div className="mt-3 space-y-3 border-t border-slate-100 pt-3 dark:border-slate-800">
          <div className="space-y-2">
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => gen("resume")}
                disabled={genBusy !== null}
                className="rounded-lg bg-brand px-2.5 py-1 text-xs font-medium text-white hover:bg-brand-dark disabled:opacity-50"
              >
                {genBusy === "resume" ? "Tailoring…" : "Tailor résumé"}
              </button>
              <button
                onClick={() => gen("cover_letter")}
                disabled={genBusy !== null}
                className="rounded-lg border border-brand px-2.5 py-1 text-xs font-medium text-brand hover:bg-brand/5 disabled:opacity-50"
              >
                {genBusy === "cover_letter" ? "Drafting…" : "Draft cover letter"}
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              <span className="self-center text-[10px] uppercase tracking-wide text-slate-400">
                Interview prep
              </span>
              <button
                onClick={() => gen("company_brief")}
                disabled={genBusy !== null}
                className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium hover:border-brand hover:text-brand disabled:opacity-50 dark:border-slate-700"
              >
                {genBusy === "company_brief" ? "Researching…" : "Company brief"}
              </button>
              <button
                onClick={() => gen("interview_questions")}
                disabled={genBusy !== null}
                className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium hover:border-brand hover:text-brand disabled:opacity-50 dark:border-slate-700"
              >
                {genBusy === "interview_questions" ? "Prepping…" : "Likely questions"}
              </button>
            </div>
          </div>

          {app.docs.length > 0 && (
            <div className="space-y-1.5">
              {app.docs.map((d) => (
                <DocView key={d.id} doc={d} />
              ))}
            </div>
          )}

          <div>
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              onBlur={saveNotes}
              placeholder="Notes…"
              rows={2}
              className="w-full rounded border border-slate-200 bg-transparent p-2 text-xs dark:border-slate-700"
            />
          </div>

          {app.events.length > 0 && (
            <ul className="space-y-0.5 text-[11px] text-slate-400">
              {[...app.events].reverse().slice(0, 6).map((ev) => (
                <li key={ev.id}>
                  · {ev.detail ?? ev.kind}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {err && <p className="mt-2 text-xs text-rose-500">{err}</p>}
    </li>
  );
}

export default function TrackerPage() {
  const [board, setBoard] = useState<BoardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getBoard()
      .then(setBoard)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  function applyChange(updated: Application) {
    setBoard((b) => {
      if (!b) return b;
      // Remove the card everywhere, then place it in its (possibly new) column.
      const columns = b.columns.map((col) => ({
        ...col,
        applications: col.applications.filter((a) => a.id !== updated.id),
      }));
      const target = columns.find((c) => c.status === updated.status);
      if (target) target.applications = [updated, ...target.applications];
      return { columns };
    });
  }

  function removeCard(id: number) {
    setBoard((b) =>
      b
        ? {
            columns: b.columns.map((col) => ({
              ...col,
              applications: col.applications.filter((a) => a.id !== id),
            })),
          }
        : b,
    );
  }

  const total = board?.columns.reduce((n, c) => n + c.applications.length, 0) ?? 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Tracker</h1>
        <p className="mt-1 text-sm text-slate-500">
          Your applications across the pipeline. Move a card by changing its status; open
          <span className="font-medium"> Details</span> to tailor a résumé or cover letter and keep
          notes. {total > 0 && `${total} tracked.`}
        </p>
      </div>

      {error && <p className="text-sm text-rose-500">{error}</p>}

      {board && total === 0 && (
        <p className="text-sm text-slate-500">
          Nothing tracked yet. Head to{" "}
          <a href="/matches" className="text-brand hover:underline">
            Matches
          </a>{" "}
          and click “Save to tracker”.
        </p>
      )}

      {board && total > 0 && (
        <div className="grid grid-flow-col auto-cols-[minmax(15rem,1fr)] gap-3 overflow-x-auto pb-4">
          {board.columns.map((col) => (
            <section
              key={col.status}
              className={`rounded-xl border border-t-4 border-slate-200 bg-slate-50/50 p-2.5 dark:border-slate-800 dark:bg-slate-900/40 ${STATUS_ACCENT[col.status]}`}
            >
              <h2 className="mb-2 flex items-center justify-between px-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
                {STATUS_LABEL[col.status]}
                <span className="rounded-full bg-slate-200 px-1.5 text-[10px] dark:bg-slate-700">
                  {col.applications.length}
                </span>
              </h2>
              <ul className="space-y-2">
                {col.applications.map((app) => (
                  <Card key={app.id} app={app} onChange={applyChange} onRemove={removeCard} />
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
