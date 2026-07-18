"""Deterministic, zero-cost resume parsing.

Phase 1 keeps this dependency-light and LLM-free: we extract text from the
uploaded file, then pull structured fields with regex + heuristics. Phase 3+
can layer a Claude "cleanup" pass on top of `parse_text` for messy resumes.
"""
from __future__ import annotations

import io
import re

# A small, extensible skills lexicon. Real matching happens in Phase 3 via
# embeddings; this is just to pre-fill the editable profile.
SKILL_LEXICON: set[str] = {
    "python", "javascript", "typescript", "java", "c++", "c#", "go", "rust", "ruby", "php", "swift",
    "kotlin", "scala", "r", "sql", "bash",
    "react", "next.js", "vue", "angular", "svelte", "node.js", "express", "django", "flask", "fastapi",
    "spring", "rails", "laravel", ".net",
    "postgresql", "mysql", "mongodb", "redis", "elasticsearch", "sqlite", "pgvector",
    "aws", "gcp", "azure", "docker", "kubernetes", "terraform", "ci/cd", "linux",
    "pytorch", "tensorflow", "scikit-learn", "pandas", "numpy", "machine learning", "deep learning",
    "nlp", "computer vision", "llm", "langchain", "hugging face",
    "git", "graphql", "rest", "grpc", "kafka", "rabbitmq", "celery", "playwright", "selenium",
}

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?){2,4}\d{2,4}")
_LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/[^\s|,)]+", re.I)
_GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[^\s|,)]+", re.I)
_URL_RE = re.compile(r"https?://[^\s|,)]+", re.I)


def extract_text(data: bytes, content_type: str, filename: str) -> str:
    """Extract raw text from PDF or DOCX bytes."""
    name = filename.lower()
    is_pdf = content_type == "application/pdf" or name.endswith(".pdf")
    is_docx = "word" in content_type or name.endswith(".docx")

    if is_pdf:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)

    if is_docx:
        import docx

        document = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in document.paragraphs)

    # Fallback: treat as UTF-8 text.
    return data.decode("utf-8", errors="ignore")


def _guess_name(lines: list[str]) -> str | None:
    """Heuristic: the first short line that isn't contact info / a heading."""
    for line in lines[:8]:
        low = line.lower()
        if not line or "@" in line or _URL_RE.search(line):
            continue
        if any(h in low for h in ("resume", "curriculum", "cv", "experience", "education")):
            continue
        words = line.split()
        if 1 <= len(words) <= 5 and sum(c.isdigit() for c in line) == 0:
            return line.strip()
    return None


def _extract_skills(text: str) -> list[str]:
    low = text.lower()
    found = []
    for skill in SKILL_LEXICON:
        # word-ish boundary match; handles "c++", ".net", "next.js"
        pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pattern, low):
            found.append(skill)
    return sorted(found)


def parse_text(text: str) -> dict:
    """Turn raw resume text into a structured, editable profile dict."""
    lines = [ln.strip() for ln in text.splitlines()]
    non_empty = [ln for ln in lines if ln]

    email_match = _EMAIL_RE.search(text)
    phone_match = _PHONE_RE.search(text)
    linkedin = _LINKEDIN_RE.search(text)
    github = _GITHUB_RE.search(text)

    links: dict[str, str] = {}
    if linkedin:
        links["linkedin"] = linkedin.group(0)
    if github:
        links["github"] = github.group(0)

    return {
        "full_name": _guess_name(non_empty),
        "email": email_match.group(0) if email_match else None,
        "phone": phone_match.group(0).strip() if phone_match else None,
        "links": links,
        "skills": _extract_skills(text),
        "raw_text": text,
    }


def parse_resume(data: bytes, content_type: str, filename: str) -> dict:
    """End-to-end: bytes -> structured profile dict."""
    text = extract_text(data, content_type, filename)
    return parse_text(text)
