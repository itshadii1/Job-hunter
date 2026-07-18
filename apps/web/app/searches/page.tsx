"use client";

import { useEffect, useState } from "react";
import {
  BOARD_PROVIDERS,
  createSearch,
  deleteSearch,
  listSearches,
  runDigests,
  type BoardProvider,
  type SavedSearch,
  type TargetCompany,
} from "@/lib/api";

function parseTargets(text: string): TargetCompany[] {
  // One "provider:slug" per line, e.g. "greenhouse:stripe".
  return text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      const [provider, slug] = l.split(":").map((s) => s.trim());
      return { provider: provider as BoardProvider, slug: slug ?? "" };
    })
    .filter((t) => BOARD_PROVIDERS.includes(t.provider) && t.slug);
}

export default function SearchesPage() {
  const [searches, setSearches] = useState<SavedSearch[]>([]);
  const [name, setName] = useState("");
  const [keywords, setKeywords] = useState("");
  const [location, setLocation] = useState("");
  const [remote, setRemote] = useState(false);
  const [minFit, setMinFit] = useState(60);
  const [targets, setTargets] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | "new" | null>(null);

  function reload() {
    listSearches().then(setSearches).catch(() => {});
  }
  useEffect(reload, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setBusyId("new");
    setNote(null);
    try {
      await createSearch({
        name: name.trim(),
        keywords: keywords.trim(),
        location: location.trim(),
        remote,
        min_fit: minFit,
        target_companies: parseTargets(targets),
      });
      setName("");
      setKeywords("");
      setLocation("");
      setTargets("");
      reload();
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Could not create");
    } finally {
      setBusyId(null);
    }
  }

  async function run(id: number) {
    setBusyId(id);
    setNote(null);
    try {
      const res = await runDigests(id);
      setNote(
        `Ran “${searches.find((s) => s.id === id)?.name}” · ${res.total_new_items} new high-fit ` +
          `job${res.total_new_items === 1 ? "" : "s"}. See the Digests tab.`,
      );
      reload();
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Run failed");
    } finally {
      setBusyId(null);
    }
  }

  async function remove(id: number) {
    try {
      await deleteSearch(id);
      reload();
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Delete failed");
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold">Saved searches</h1>
        <p className="mt-1 text-sm text-slate-500">
          Reusable searches you can run on demand — or nightly via the digest worker. Add target
          company boards (Greenhouse / Lever / Ashby) to poll the freshest listings straight from the
          source.
        </p>
      </div>

      <form
        onSubmit={create}
        className="grid gap-3 rounded-xl border border-slate-200 p-4 dark:border-slate-800 sm:grid-cols-2"
      >
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Name (e.g. Senior backend, remote)"
          className="rounded border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700 sm:col-span-2"
        />
        <input
          value={keywords}
          onChange={(e) => setKeywords(e.target.value)}
          placeholder="Keywords (e.g. backend engineer python)"
          className="rounded border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
        />
        <input
          value={location}
          onChange={(e) => setLocation(e.target.value)}
          placeholder="Location (e.g. Bengaluru, or blank)"
          className="rounded border border-slate-300 bg-transparent px-3 py-2 text-sm dark:border-slate-700"
        />
        <textarea
          value={targets}
          onChange={(e) => setTargets(e.target.value)}
          placeholder={"Target company boards, one per line:\ngreenhouse:stripe\nlever:netflix\nashby:ramp"}
          rows={3}
          className="rounded border border-slate-300 bg-transparent px-3 py-2 font-mono text-xs dark:border-slate-700 sm:col-span-2"
        />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={remote} onChange={(e) => setRemote(e.target.checked)} />
          Remote only
        </label>
        <label className="flex items-center gap-2 text-sm">
          Min fit
          <input
            type="number"
            min={0}
            max={100}
            value={minFit}
            onChange={(e) => setMinFit(Number(e.target.value))}
            className="w-20 rounded border border-slate-300 bg-transparent px-2 py-1 dark:border-slate-700"
          />
        </label>
        <div className="sm:col-span-2">
          <button
            type="submit"
            disabled={busyId === "new"}
            className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50"
          >
            {busyId === "new" ? "Saving…" : "Save search"}
          </button>
        </div>
      </form>

      {note && <p className="text-sm text-slate-500">{note}</p>}

      <ul className="space-y-3">
        {searches.map((s) => (
          <li
            key={s.id}
            className="flex items-start justify-between gap-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800"
          >
            <div className="min-w-0">
              <p className="font-medium">{s.name}</p>
              <p className="text-sm text-slate-500">
                {s.keywords || <span className="italic">no keywords</span>}
                {s.location ? ` · ${s.location}` : ""}
                {s.remote ? " · remote" : ""} · min fit {s.min_fit}
              </p>
              {s.target_companies.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {s.target_companies.map((t, i) => (
                    <span
                      key={i}
                      className="rounded-full bg-slate-100 px-2 py-0.5 text-xs dark:bg-slate-800"
                    >
                      {t.provider}:{t.slug}
                    </span>
                  ))}
                </div>
              )}
              {s.last_run_at && (
                <p className="mt-1 text-xs text-slate-400">
                  Last run {new Date(s.last_run_at).toLocaleString()}
                </p>
              )}
            </div>
            <div className="flex shrink-0 gap-2">
              <button
                onClick={() => run(s.id)}
                disabled={busyId === s.id}
                className="rounded-lg bg-brand px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50"
              >
                {busyId === s.id ? "Running…" : "Run now"}
              </button>
              <button
                onClick={() => remove(s.id)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm hover:border-rose-400 hover:text-rose-500 dark:border-slate-700"
              >
                Delete
              </button>
            </div>
          </li>
        ))}
        {searches.length === 0 && (
          <li className="text-sm text-slate-500">No saved searches yet. Create one above.</li>
        )}
      </ul>
    </div>
  );
}
