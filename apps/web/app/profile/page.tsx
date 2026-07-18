"use client";

import { useEffect, useState } from "react";
import { getProfile, updateProfile, type Profile } from "@/lib/api";

const FIELD =
  "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900";

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [skillsText, setSkillsText] = useState("");
  const [rolesText, setRolesText] = useState("");
  const [locationsText, setLocationsText] = useState("");

  useEffect(() => {
    getProfile()
      .then((p) => {
        setProfile(p);
        setSkillsText((p.skills ?? []).join(", "));
        setRolesText((p.preferences?.roles ?? []).join(", "));
        setLocationsText((p.preferences?.locations ?? []).join(", "));
      })
      .catch((e) => setStatus(e.message))
      .finally(() => setLoading(false));
  }, []);

  function set<K extends keyof Profile>(key: K, value: Profile[K]) {
    setProfile((p) => (p ? { ...p, [key]: value } : p));
  }

  const toList = (s: string) =>
    s
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean);

  async function save() {
    if (!profile) return;
    setSaving(true);
    setStatus(null);
    try {
      const updated = await updateProfile({
        full_name: profile.full_name,
        email: profile.email,
        phone: profile.phone,
        location: profile.location,
        headline: profile.headline,
        summary: profile.summary,
        skills: toList(skillsText),
        preferences: {
          roles: toList(rolesText),
          locations: toList(locationsText),
          remote: profile.preferences?.remote ?? "any",
          salary_floor: profile.preferences?.salary_floor ?? null,
          seniority: profile.preferences?.seniority ?? null,
          industries: profile.preferences?.industries ?? [],
        },
      } as Partial<Profile>);
      setProfile(updated);
      setStatus("Saved ✓");
    } catch (e) {
      setStatus(e instanceof Error ? e.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <p className="text-sm text-slate-500">Loading…</p>;
  if (!profile) return <p className="text-sm text-red-600">{status ?? "No profile."}</p>;

  const prefs = profile.preferences ?? {};

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Your profile</h1>
        <button
          onClick={save}
          disabled={saving}
          className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50"
        >
          {saving ? "Saving…" : "Save"}
        </button>
      </div>

      <section className="space-y-4">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Details</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <Labeled label="Full name">
            <input className={FIELD} value={profile.full_name ?? ""} onChange={(e) => set("full_name", e.target.value)} />
          </Labeled>
          <Labeled label="Email">
            <input className={FIELD} value={profile.email ?? ""} onChange={(e) => set("email", e.target.value)} />
          </Labeled>
          <Labeled label="Phone">
            <input className={FIELD} value={profile.phone ?? ""} onChange={(e) => set("phone", e.target.value)} />
          </Labeled>
          <Labeled label="Location">
            <input className={FIELD} value={profile.location ?? ""} onChange={(e) => set("location", e.target.value)} />
          </Labeled>
        </div>
        <Labeled label="Headline">
          <input className={FIELD} value={profile.headline ?? ""} onChange={(e) => set("headline", e.target.value)} />
        </Labeled>
        <Labeled label="Skills (comma-separated)">
          <textarea className={FIELD} rows={2} value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
        </Labeled>
      </section>

      <section className="space-y-4">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Job preferences</h2>
        <Labeled label="Target roles (comma-separated)">
          <input className={FIELD} value={rolesText} onChange={(e) => setRolesText(e.target.value)} />
        </Labeled>
        <Labeled label="Locations (comma-separated — drives which job sources we search)">
          <input className={FIELD} value={locationsText} onChange={(e) => setLocationsText(e.target.value)} />
        </Labeled>
        <div className="grid gap-4 sm:grid-cols-3">
          <Labeled label="Remote">
            <select
              className={FIELD}
              value={prefs.remote ?? "any"}
              onChange={(e) => set("preferences", { ...prefs, remote: e.target.value })}
            >
              {["any", "remote", "hybrid", "onsite"].map((o) => (
                <option key={o} value={o}>
                  {o}
                </option>
              ))}
            </select>
          </Labeled>
          <Labeled label="Seniority">
            <input
              className={FIELD}
              value={prefs.seniority ?? ""}
              onChange={(e) => set("preferences", { ...prefs, seniority: e.target.value })}
            />
          </Labeled>
          <Labeled label="Salary floor">
            <input
              type="number"
              className={FIELD}
              value={prefs.salary_floor ?? ""}
              onChange={(e) =>
                set("preferences", { ...prefs, salary_floor: e.target.value ? Number(e.target.value) : null })
              }
            />
          </Labeled>
        </div>
      </section>

      {status && <p className="text-sm text-slate-500">{status}</p>}
    </div>
  );
}

function Labeled({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block space-y-1">
      <span className="text-xs font-medium text-slate-500">{label}</span>
      {children}
    </label>
  );
}
