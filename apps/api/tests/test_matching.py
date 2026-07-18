import numpy as np

from app.ai.embeddings import HashingEmbedder, cosine_topk
from app.ai.reranker import Candidate, HeuristicReranker
from app.models import Job, Profile


def test_hashing_embedder_is_deterministic_and_normalized():
    emb = HashingEmbedder()
    a1 = emb.embed(["python fastapi docker"])[0]
    a2 = emb.embed(["python fastapi docker"])[0]
    assert a1 == a2  # deterministic
    assert abs(np.linalg.norm(a1) - 1.0) < 1e-5  # L2-normalized


def test_similar_text_scores_higher():
    emb = HashingEmbedder()
    query = emb.embed(["senior python backend engineer fastapi postgres"])[0]
    docs = emb.embed([
        "python backend engineer fastapi postgres api",  # close
        "graphic designer photoshop illustrator branding",  # far
    ])
    top = cosine_topk(query, np.asarray(docs, dtype=np.float32), k=2)
    assert top[0][0] == 0  # the close doc ranks first
    assert top[0][1] > top[1][1]


def test_heuristic_reranker_scores_and_finds_gaps():
    profile = Profile(skills=["python", "fastapi", "docker"])
    job = Job(
        id=1,
        title="Backend Engineer",
        description="We need Python, FastAPI, Kubernetes and PostgreSQL experience.",
        url="http://x",
        source="mock",
        external_id="1",
        dedup_hash="h",
    )
    scored = HeuristicReranker().rerank(profile, [Candidate(job=job, recall_score=0.8)])
    s = scored[0]
    assert 1 <= s.fit_score <= 100
    assert "python" in s.matched_skills and "fastapi" in s.matched_skills
    assert "kubernetes" in s.skill_gaps and "postgresql" in s.skill_gaps
    assert s.model == "heuristic-v1"
