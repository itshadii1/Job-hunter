const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface Preferences {
  roles: string[];
  locations: string[];
  remote: string;
  salary_floor: number | null;
  seniority: string | null;
  industries: string[];
}

export interface Profile {
  id: number;
  full_name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  headline: string | null;
  summary: string | null;
  links: Record<string, string>;
  skills: string[];
  preferences: Partial<Preferences>;
  updated_at: string | null;
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function getProfile(): Promise<Profile> {
  return handle(await fetch(`${BASE}/profile`, { cache: "no-store" }));
}

export async function updateProfile(patch: Partial<Profile>): Promise<Profile> {
  return handle(
    await fetch(`${BASE}/profile`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  );
}

export async function uploadResume(
  file: File,
): Promise<{ resume_id: number; filename: string; size_bytes: number; profile: Profile }> {
  const form = new FormData();
  form.append("file", file);
  return handle(await fetch(`${BASE}/resume/upload`, { method: "POST", body: form }));
}

export interface Job {
  id: number;
  source: string;
  title: string;
  company_name: string | null;
  location: string | null;
  remote: boolean;
  url: string;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  posted_at: string | null;
}

export interface SearchResponse {
  sources: string[];
  found: number;
  after_dedup: number;
  new: number;
  errors: string[];
  jobs: Job[];
}

export interface SearchParams {
  keywords: string;
  location?: string;
  remote?: boolean;
  limit?: number;
}

export async function searchJobs(params: SearchParams): Promise<SearchResponse> {
  return handle(
    await fetch(`${BASE}/jobs/search`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    }),
  );
}

export async function listJobs(): Promise<Job[]> {
  return handle(await fetch(`${BASE}/jobs?limit=100`, { cache: "no-store" }));
}

export interface Match {
  job_id: number;
  fit_score: number;
  recall_score: number;
  matched_skills: string[];
  skill_gaps: string[];
  reasons: string | null;
  model: string;
  computed_at: string | null;
  job: Job;
}

export interface MatchRunResponse {
  reranker: string;
  llm_used: boolean;
  budget_remaining_usd: number;
  count: number;
  matches: Match[];
}

export async function runMatch(): Promise<MatchRunResponse> {
  return handle(await fetch(`${BASE}/match/run`, { method: "POST" }));
}

export async function listMatches(): Promise<Match[]> {
  return handle(await fetch(`${BASE}/match?limit=100`, { cache: "no-store" }));
}

// ---- Phase 4: application tracker + generated docs ----

export const APPLICATION_STATUSES = [
  "saved",
  "applied",
  "interviewing",
  "offer",
  "rejected",
  "closed",
] as const;
export type ApplicationStatus = (typeof APPLICATION_STATUSES)[number];

export type DocKind =
  | "resume"
  | "cover_letter"
  | "company_brief"
  | "interview_questions";

export interface GeneratedDoc {
  id: number;
  kind: DocKind;
  content: string;
  model: string;
  ats_score: number | null;
  created_at: string | null;
}

export interface ApplicationEvent {
  id: number;
  kind: string;
  detail: string | null;
  created_at: string | null;
}

export interface Application {
  id: number;
  job_id: number;
  status: ApplicationStatus;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
  job: Job;
  events: ApplicationEvent[];
  docs: GeneratedDoc[];
}

export interface BoardColumn {
  status: ApplicationStatus;
  applications: Application[];
}

export interface BoardResponse {
  columns: BoardColumn[];
}

export async function getBoard(): Promise<BoardResponse> {
  return handle(await fetch(`${BASE}/applications/board`, { cache: "no-store" }));
}

export async function saveApplication(
  jobId: number,
  status: ApplicationStatus = "saved",
): Promise<Application> {
  return handle(
    await fetch(`${BASE}/applications`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId, status }),
    }),
  );
}

export async function updateApplication(
  id: number,
  patch: { status?: ApplicationStatus; notes?: string },
): Promise<Application> {
  return handle(
    await fetch(`${BASE}/applications/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
  );
}

export async function deleteApplication(id: number): Promise<void> {
  const res = await fetch(`${BASE}/applications/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(res.statusText);
}

export async function generateDoc(id: number, kind: DocKind): Promise<GeneratedDoc> {
  return handle(
    await fetch(`${BASE}/applications/${id}/docs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind }),
    }),
  );
}

// ---- Phase 5: saved searches + digests ----

export const BOARD_PROVIDERS = ["greenhouse", "lever", "ashby"] as const;
export type BoardProvider = (typeof BOARD_PROVIDERS)[number];

export interface TargetCompany {
  provider: BoardProvider;
  slug: string;
}

export interface SavedSearch {
  id: number;
  name: string;
  keywords: string;
  location: string;
  remote: boolean;
  target_companies: TargetCompany[];
  min_fit: number;
  last_run_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SavedSearchInput {
  name: string;
  keywords?: string;
  location?: string;
  remote?: boolean;
  target_companies?: TargetCompany[];
  min_fit?: number;
}

export interface DigestItem {
  job_id: number;
  title: string;
  company: string | null;
  location: string | null;
  url: string;
  source: string;
  fit_score: number;
  reasons: string | null;
}

export interface Digest {
  id: number;
  saved_search_id: number | null;
  title: string;
  items: DigestItem[];
  item_count: number;
  emailed: boolean;
  read: boolean;
  created_at: string | null;
}

export interface DigestRunResponse {
  ran: number;
  total_new_items: number;
  digests: Digest[];
}

export async function listSearches(): Promise<SavedSearch[]> {
  return handle(await fetch(`${BASE}/searches`, { cache: "no-store" }));
}

export async function createSearch(input: SavedSearchInput): Promise<SavedSearch> {
  return handle(
    await fetch(`${BASE}/searches`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    }),
  );
}

export async function deleteSearch(id: number): Promise<void> {
  const res = await fetch(`${BASE}/searches/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error(res.statusText);
}

export async function runDigests(savedSearchId?: number): Promise<DigestRunResponse> {
  return handle(
    await fetch(`${BASE}/digests/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ saved_search_id: savedSearchId ?? null }),
    }),
  );
}

export async function listDigests(): Promise<Digest[]> {
  return handle(await fetch(`${BASE}/digests`, { cache: "no-store" }));
}

// ---- Phase 6: analytics ----

export interface Funnel {
  total: number;
  by_status: Record<string, number>;
  submitted: number;
  responses: number;
  interviews: number;
  offers: number;
  response_rate: number;
  interview_rate: number;
  offer_rate: number;
  docs_generated: number;
}

export async function getFunnel(): Promise<Funnel> {
  return handle(await fetch(`${BASE}/analytics/funnel`, { cache: "no-store" }));
}
