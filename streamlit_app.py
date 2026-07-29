"""JobHunter AI — Streamlit UI.

A single-file Streamlit front end that reuses the FastAPI backend's Python
directly (no HTTP layer): it opens a DB session and calls the same router/service
functions the REST API exposes. Deploys free to Streamlit Community Cloud with a
free Neon Postgres — see DEPLOY.md.

Runs entirely on the free local funnel (numpy embeddings + truthful templates);
add ANTHROPIC_API_KEY in Streamlit secrets only if you want Claude upgrades.
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from pathlib import Path

import streamlit as st

# set_page_config must be the very first Streamlit command in the script.
st.set_page_config(page_title="JobHunter AI", page_icon="🎯", layout="wide")

# --- Make the backend importable + seed config from secrets ----------------
# Must happen BEFORE importing anything under `app.` (config is cached on first
# read). On Streamlit Cloud these come from the app's Secrets; locally they fall
# back to a throwaway SQLite file.
sys.path.insert(0, str(Path(__file__).parent / "apps" / "api"))

_SECRET_KEYS = (
    "DATABASE_URL", "ANTHROPIC_API_KEY", "ADZUNA_APP_ID", "ADZUNA_APP_KEY",
    "DEFAULT_COUNTRY", "ENABLE_MOCK_JOBS", "ENABLE_FREE_SOURCES", "EMAIL_ENABLED", "SMTP_HOST",
    "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "DIGEST_EMAIL_TO",
)
# Touching st.secrets with no secrets file renders an error banner *per access*,
# so check the file exists first. These are the two paths Streamlit reads, and
# Community Cloud materialises the app's Secrets into the home-directory one.
_SECRET_FILES = (
    Path.home() / ".streamlit" / "secrets.toml",
    Path(__file__).parent / ".streamlit" / "secrets.toml",
)
if any(p.exists() for p in _SECRET_FILES):
    for _k in _SECRET_KEYS:
        if _k in st.secrets:  # type: ignore[operator]
            os.environ[_k] = str(st.secrets[_k])
os.environ.setdefault("DATABASE_URL", "sqlite:///./streamlit_dev.db")

from app.connectors.base import JobQuery  # noqa: E402
from app.connectors.company_boards import PROVIDERS  # noqa: E402
from app.database import SessionLocal, init_db  # noqa: E402
from app.deps import current_user  # noqa: E402
from app.models import APPLICATION_STATUSES, Job  # noqa: E402
from app.routers import analytics as analytics_router  # noqa: E402
from app.routers import automation, jobs as jobs_router, match, tracker  # noqa: E402
from app.routers import profile as profile_router  # noqa: E402
from app.schemas import (  # noqa: E402
    ApplicationCreate,
    ApplicationUpdate,
    DigestOut,
    DigestRunRequest,
    GenerateDocRequest,
    JobOut,
    ProfileUpdate,
    SavedSearchCreate,
    SavedSearchOut,
    SearchRequest,
    TargetCompany,
)
from app.services.resume_parser import parse_resume  # noqa: E402
from app.services.search import purge_sample_jobs  # noqa: E402


@st.cache_resource
def _bootstrap() -> bool:
    init_db()
    return True


_bootstrap()


@contextmanager
def session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _uid() -> int:
    with session() as db:
        return current_user(db).id


DOC_LABELS = {
    "resume": "Résumé",
    "cover_letter": "Cover letter",
    "company_brief": "Company brief",
    "interview_questions": "Likely questions",
}
STATUS_LABELS = {s: s.capitalize() for s in APPLICATION_STATUSES}


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def page_profile() -> None:
    st.header("Profile & résumé")
    st.caption("Upload a résumé to pre-fill your profile, then edit anything. Parsing is local — "
               "nothing is sent to any AI.")

    up = st.file_uploader("Upload résumé (PDF or DOCX)", type=["pdf", "docx"])
    if up is not None and st.button("Parse & fill profile"):
        try:
            parsed = parse_resume(up.getvalue(), up.type or "", up.name)
            with session() as db:
                p = current_user(db).profile
                p.raw_text = parsed.get("raw_text")
                if parsed.get("full_name") and not p.full_name:
                    p.full_name = parsed["full_name"]
                if parsed.get("email") and not p.email:
                    p.email = parsed["email"]
                if parsed.get("phone") and not p.phone:
                    p.phone = parsed["phone"]
                if parsed.get("links"):
                    p.links = {**(p.links or {}), **parsed["links"]}
                if parsed.get("skills"):
                    p.skills = sorted(set(p.skills or []) | set(parsed["skills"]))
                db.commit()
            st.success("Parsed and merged into your profile.")
        except Exception as exc:  # noqa: BLE001
            st.error(f"Could not parse résumé: {exc}")

    with session() as db:
        p = current_user(db).profile
        cur = {
            "full_name": p.full_name or "", "email": p.email or "", "phone": p.phone or "",
            "location": p.location or "", "headline": p.headline or "", "summary": p.summary or "",
            "skills": ", ".join(p.skills or []),
            "prefs": p.preferences or {},
        }

    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        full_name = c1.text_input("Full name", cur["full_name"])
        email = c2.text_input("Email", cur["email"])
        phone = c1.text_input("Phone", cur["phone"])
        location = c2.text_input("Location", cur["location"])
        headline = st.text_input("Headline", cur["headline"])
        summary = st.text_area("Summary", cur["summary"], height=100)
        skills = st.text_area("Skills (comma-separated)", cur["skills"], height=80)
        st.markdown("**Preferences**")
        c3, c4, c5 = st.columns(3)
        roles = c3.text_input("Target roles (comma-sep)", ", ".join(cur["prefs"].get("roles", [])))
        remote = c4.selectbox("Remote", ["any", "remote", "hybrid", "onsite"],
                              index=["any", "remote", "hybrid", "onsite"].index(
                                  cur["prefs"].get("remote", "any")))
        seniority = c5.text_input("Seniority", cur["prefs"].get("seniority") or "")
        if st.form_submit_button("Save profile"):
            patch = ProfileUpdate(
                full_name=full_name or None, email=email or None, phone=phone or None,
                location=location or None, headline=headline or None, summary=summary or None,
                skills=[s.strip() for s in skills.split(",") if s.strip()],
                preferences={
                    "roles": [r.strip() for r in roles.split(",") if r.strip()],
                    "remote": remote,
                    "seniority": seniority or None,
                },
            )
            with session() as db:
                profile_router.update_profile(patch, current_user(db), db)
            st.success("Profile saved.")


def _fmt_salary(job: dict) -> str:
    lo, hi = job.get("salary_min"), job.get("salary_max")
    if not lo and not hi:
        return ""
    cur = job.get("salary_currency") or ""
    if lo and hi and int(lo) != int(hi):
        return f"{cur} {int(lo):,}–{int(hi):,}".strip()
    return f"{cur} {int(lo or hi):,}+".strip()


def _fmt_posted(job: dict) -> str:
    val = job.get("posted_at")
    if not val:
        return ""
    return f"posted {str(val)[:10]}"


def _job_row(job: dict, key: str) -> None:
    c1, c2 = st.columns([5, 1])
    with c1:
        st.markdown(f"**[{job['title']}]({job['url']})** — {job.get('company_name') or '—'}"
                    + (f" · {job['location']}" if job.get("location") else "")
                    + (" · 🌍 remote" if job.get("remote") else ""))
        meta = " · ".join(x for x in (job.get("source", ""), _fmt_salary(job), _fmt_posted(job)) if x)
        st.caption(meta)
        if job.get("description"):
            with st.expander("Description"):
                st.write(job["description"][:3000])
    if c2.button("Save", key=key):
        with session() as db:
            try:
                tracker.create_application(ApplicationCreate(job_id=job["id"]), current_user(db), db)
                st.toast("Saved to tracker")
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))


def _render_job_list(jobs: list[dict], key_prefix: str) -> None:
    """Job list with source filter and sorting."""
    if not jobs:
        st.info("Nothing to show yet.")
        return
    sources = sorted({j.get("source", "?") for j in jobs})
    c1, c2 = st.columns([3, 2])
    picked = c1.multiselect("Filter by source", sources, default=sources,
                            key=f"{key_prefix}_src")
    order = c2.selectbox("Sort by", ["Relevance", "Newest first", "Salary (high→low)"],
                         key=f"{key_prefix}_sort")
    shown = [j for j in jobs if j.get("source") in picked]
    if order == "Newest first":
        shown = sorted(shown, key=lambda j: str(j.get("posted_at") or ""), reverse=True)
    elif order == "Salary (high→low)":
        shown = sorted(shown, key=lambda j: j.get("salary_max") or j.get("salary_min") or 0,
                       reverse=True)
    st.caption(f"{len(shown)} of {len(jobs)} shown")
    for i, job in enumerate(shown):
        _job_row(job, key=f"{key_prefix}_{job['id']}_{i}")


def page_jobs() -> None:
    st.header("Find jobs")
    st.caption("Searches real job boards — free sources (Remotive, Jobicy, Arbeitnow) work with "
               "zero keys; add Adzuna keys for broader, location-specific coverage.")
    tab_search, tab_browse = st.tabs(["🔎 Search", "🗂 Recently fetched"])

    with tab_search:
        with st.form("search_form"):
            c1, c2, c3 = st.columns([3, 2, 1])
            kw = c1.text_input("Keywords", "backend engineer")
            loc = c2.text_input("Location", "Remote")
            remote = c3.checkbox("Remote", True)
            go = st.form_submit_button("Search")
        if go:
            with st.spinner("Searching job boards…"):
                with session() as db:
                    resp = jobs_router.search_jobs(
                        SearchRequest(keywords=kw, location=loc, remote=remote, limit=25), db)
            st.session_state["search"] = resp.model_dump()
            if not resp.sources:
                st.error(
                    "**No job source is active, so nothing was searched.** Free sources are "
                    "disabled (`ENABLE_FREE_SOURCES=false`) and no Adzuna keys are set. "
                    "Re-enable free sources or add `ADZUNA_APP_ID`/`ADZUNA_APP_KEY`.",
                    icon="🔌",
                )
            else:
                st.success(f"{resp.found} found · {resp.new} new · "
                           f"sources: {', '.join(resp.sources)}")
            for err in resp.errors:
                st.warning(f"A source failed and was skipped: `{err}`", icon="⚠️")
            if "mock" in resp.sources:
                st.warning(
                    "These are **sample listings, not real jobs**, and their apply links go "
                    "nowhere. Unset `ENABLE_MOCK_JOBS` to search actual postings.",
                    icon="⚠️",
                )

        data = st.session_state.get("search")
        if data:
            _render_job_list(data["jobs"], key_prefix="savejob")

    with tab_browse:
        st.caption("Everything fetched so far, across all searches and digests — newest first.")
        with session() as db:
            recent = [JobOut.model_validate(j).model_dump()
                      for j in jobs_router.list_jobs(db, limit=100, offset=0)]
        _render_job_list(recent, key_prefix="recent")


def page_matches() -> None:
    st.header("Matches")
    st.caption("Ranked by fit against your profile. Free local funnel by default; add a Claude key "
               "for richer explanations.")
    if st.button("Run matching"):
        with session() as db:
            resp = match.run(current_user(db), db)
        st.session_state["matches"] = resp.model_dump()
        st.success(f"{resp.count} ranked · {'Claude' if resp.llm_used else 'heuristic'} reranker · "
                   f"${resp.budget_remaining_usd:.2f} AI budget left today")

    data = st.session_state.get("matches")
    if not data:
        with session() as db:
            rows = match.list_matches(current_user(db), db, limit=100)
            data = {"matches": [m.model_dump() for m in rows]}

    # Matching ranks whatever is in the jobs table, so sample rows stored before
    # real keys were added keep surfacing with dead apply links.
    sample = [m for m in data["matches"] if m["job"].get("source") == "mock"]
    if sample:
        st.warning(
            f"{len(sample)} of these are **sample listings with dead apply links**, left over "
            "from searches run before a real job source was configured.",
            icon="⚠️",
        )
        if st.button(f"Remove {len(sample)} sample jobs"):
            with session() as db:
                removed = purge_sample_jobs(db)
            st.session_state.pop("matches", None)
            st.success(f"Removed {removed} sample jobs. Run a search, then match again.")
            st.rerun()

    if data["matches"]:
        min_fit = st.slider("Minimum fit", 0, 100, 0, key="matches_min_fit")
        data = {"matches": [m for m in data["matches"] if m["fit_score"] >= min_fit]}

    for m in data["matches"]:
        job = m["job"]
        with st.container(border=True):
            c1, c2 = st.columns([1, 6])
            c1.metric("Fit", m["fit_score"])
            with c2:
                st.markdown(f"**[{job['title']}]({job['url']})** — {job.get('company_name') or '—'}")
                if m.get("reasons"):
                    st.write(m["reasons"])
                chips = " ".join(f"`{s}`" for s in m.get("matched_skills", []))
                gaps = " ".join(f"`–{s}`" for s in m.get("skill_gaps", []))
                if chips or gaps:
                    st.caption(f"Matches: {chips}   Gaps: {gaps}")
                if st.button("Save to tracker", key=f"savematch_{job['id']}"):
                    with session() as db:
                        tracker.create_application(ApplicationCreate(job_id=job["id"]),
                                                   current_user(db), db)
                    st.toast("Saved to tracker")


def page_tracker() -> None:
    st.header("Tracker")
    st.caption("Move a card by changing its status. Generate tailored docs and interview prep per job.")
    with session() as db:
        board = tracker.board(current_user(db), db).model_dump()

    all_apps = [(col["status"], app) for col in board["columns"] for app in col["applications"]]
    if all_apps:
        import csv
        import io

        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["status", "title", "company", "location", "url", "source", "notes"])
        for status, app in all_apps:
            j = app["job"]
            w.writerow([status, j.get("title"), j.get("company_name"), j.get("location"),
                        j.get("url"), j.get("source"), app.get("notes") or ""])
        st.download_button("⬇️ Export applications (CSV)", buf.getvalue(),
                           file_name="applications.csv", mime="text/csv")

    cols = st.columns(len(board["columns"]))
    for col_ui, column in zip(cols, board["columns"]):
        with col_ui:
            st.markdown(f"**{STATUS_LABELS[column['status']]}** ({len(column['applications'])})")
            for app in column["applications"]:
                _tracker_card(app)


def _tracker_card(app: dict) -> None:
    job = app["job"]
    with st.container(border=True):
        st.markdown(f"**[{job['title']}]({job['url']})**")
        st.caption(job.get("company_name") or "—")
        new_status = st.selectbox(
            "Status", list(APPLICATION_STATUSES),
            index=list(APPLICATION_STATUSES).index(app["status"]),
            key=f"status_{app['id']}", label_visibility="collapsed",
        )
        if new_status != app["status"]:
            with session() as db:
                tracker.update_application(app["id"], ApplicationUpdate(status=new_status),
                                           current_user(db), db)
            st.rerun()

        with st.expander(f"Details · {len(app['docs'])} doc(s)"):
            c1, c2 = st.columns(2)
            kinds = [("resume", "Tailor résumé"), ("cover_letter", "Cover letter"),
                     ("company_brief", "Company brief"), ("interview_questions", "Likely Qs")]
            for (kind, label), c in zip(kinds, [c1, c2, c1, c2]):
                if c.button(label, key=f"gen_{kind}_{app['id']}"):
                    with session() as db:
                        try:
                            tracker.generate_application_doc(
                                app["id"], GenerateDocRequest(kind=kind), current_user(db), db)
                            st.toast(f"Generated {DOC_LABELS[kind]}")
                        except Exception as exc:  # noqa: BLE001
                            st.error(str(exc))
                    st.rerun()

            if app["docs"]:
                # Tabs (not expanders) so this can live inside the Details expander.
                titles = []
                for d in app["docs"]:
                    t = DOC_LABELS.get(d["kind"], d["kind"])
                    if d.get("ats_score") is not None:
                        t += f" · ATS {d['ats_score']}"
                    titles.append(t)
                for tab, d in zip(st.tabs(titles), app["docs"]):
                    with tab:
                        st.markdown(d["content"])

            notes = st.text_area("Notes", app.get("notes") or "", key=f"notes_{app['id']}")
            if st.button("Save notes", key=f"savenotes_{app['id']}"):
                with session() as db:
                    tracker.update_application(app["id"], ApplicationUpdate(notes=notes),
                                               current_user(db), db)
                st.toast("Notes saved")


def page_searches() -> None:
    st.header("Saved searches & digests")
    st.caption("Reusable searches + target company boards. Run to build a digest of new high-fit jobs.")

    with st.form("saved_search_form"):
        name = st.text_input("Name", "Backend, remote")
        c1, c2, c3 = st.columns(3)
        kw = c1.text_input("Keywords", "backend engineer")
        loc = c2.text_input("Location", "")
        min_fit = c3.slider("Min fit", 0, 100, 60)
        remote = st.checkbox("Remote only", True)
        boards = st.text_area(
            f"Target company boards, one per line ({', '.join(PROVIDERS)}:slug)",
            placeholder="greenhouse:stripe\nlever:netflix", height=80)
        if st.form_submit_button("Save search"):
            targets = []
            for line in boards.splitlines():
                line = line.strip()
                if ":" in line:
                    prov, slug = line.split(":", 1)
                    if prov.strip() in PROVIDERS and slug.strip():
                        targets.append(TargetCompany(provider=prov.strip(), slug=slug.strip()))
            with session() as db:
                try:
                    automation.create_search(SavedSearchCreate(
                        name=name, keywords=kw, location=loc, remote=remote, min_fit=min_fit,
                        target_companies=targets), current_user(db), db)
                    st.success("Saved.")
                except Exception as exc:  # noqa: BLE001
                    st.error(str(exc))

    with session() as db:
        searches = [SavedSearchOut.model_validate(s).model_dump()
                    for s in automation.list_searches(current_user(db), db)]

    for s in searches:
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"**{s['name']}** — _{s['keywords'] or 'no keywords'}_ · min fit {s['min_fit']}")
        if c2.button("Run", key=f"runsearch_{s['id']}"):
            with session() as db:
                res = automation.run_digests(DigestRunRequest(saved_search_id=s["id"]),
                                             current_user(db), db)
            st.success(f"{res.total_new_items} new high-fit jobs. See below.")

    st.divider()
    st.subheader("Digests")
    if st.button("Run all searches now"):
        with session() as db:
            res = automation.run_digests(DigestRunRequest(), current_user(db), db)
        st.success(f"Ran {res.ran} · {res.total_new_items} new items.")
    with session() as db:
        digests = [DigestOut.model_validate(d).model_dump()
                   for d in automation.list_digests(current_user(db), db, limit=20)]

    for d in digests:
        with st.expander(f"{d['title']}  ·  {d['item_count']} items"):
            for it in d["items"]:
                st.markdown(f"**[{it['fit_score']}] [{it['title']}]({it['url']})** — "
                            f"{it.get('company') or '—'}  `{it['source']}`")
                if it.get("reasons"):
                    st.caption(it["reasons"])


def page_analytics() -> None:
    st.header("Analytics")
    with session() as db:
        f = analytics_router.get_funnel(current_user(db), db).model_dump()
    if f["total"] == 0:
        st.info("No applications tracked yet. Save some jobs in the Tracker.")
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tracked", f["total"])
    c2.metric("Response rate", f"{f['response_rate']}%")
    c3.metric("Interview rate", f"{f['interview_rate']}%")
    c4.metric("Offer rate", f"{f['offer_rate']}%")
    st.bar_chart(f["by_status"])
    st.caption(f"{f['docs_generated']} tailored documents generated.")


# ---------------------------------------------------------------------------
# Shell
# ---------------------------------------------------------------------------
PAGES = {
    "Profile & résumé": page_profile,
    "Find jobs": page_jobs,
    "Matches": page_matches,
    "Tracker": page_tracker,
    "Searches & digests": page_searches,
    "Analytics": page_analytics,
}

st.sidebar.title("🎯 JobHunter AI")
choice = st.sidebar.radio("Go to", list(PAGES.keys()))
st.sidebar.divider()
_has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
st.sidebar.caption(("🟢 Claude enabled" if _has_key else "⚪️ Running free (no Claude key)")
                   + " — all features work either way.")

from app.connectors.registry import active_connectors  # noqa: E402

_active = [c.name for c in active_connectors("")]
if _active:
    st.sidebar.caption("Job sources: " + ", ".join(f"`{n}`" for n in _active))
else:
    st.sidebar.caption("🔌 No job sources active — searches will return nothing.")

PAGES[choice]()
