"""Daily LLM spend guard. Cheap insurance against a runaway bill."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import LlmUsage


def spend_today(db: Session) -> float:
    rows = db.scalars(select(LlmUsage).where(LlmUsage.day == date.today())).all()
    return sum(r.est_cost_usd for r in rows)


def budget_remaining(db: Session) -> float:
    return max(0.0, get_settings().daily_llm_budget_usd - spend_today(db))


def can_spend(db: Session) -> bool:
    return budget_remaining(db) > 0.0


def estimate_cost(model_in_per_mtok: float, model_out_per_mtok: float, in_tok: int, out_tok: int) -> float:
    return (in_tok / 1_000_000) * model_in_per_mtok + (out_tok / 1_000_000) * model_out_per_mtok


def log_usage(db: Session, model: str, in_tok: int, out_tok: int, est_cost: float) -> None:
    db.add(
        LlmUsage(
            day=date.today(),
            model=model,
            input_tokens=in_tok,
            output_tokens=out_tok,
            est_cost_usd=est_cost,
        )
    )
    db.commit()
