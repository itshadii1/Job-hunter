from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Job(Base):
    """A normalized job posting aggregated from a source connector.

    Uniqueness:
      - (source, external_id) makes re-ingesting the same source idempotent.
      - dedup_hash (title+company) lets us collapse the same role across sources.
    """

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_job_source_external"),
        Index("ix_job_dedup_hash", "dedup_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    source: Mapped[str] = mapped_column(String(64), index=True)
    external_id: Mapped[str] = mapped_column(String(255))
    dedup_hash: Mapped[str] = mapped_column(String(64))

    title: Mapped[str] = mapped_column(String(512))
    company_name: Mapped[str | None] = mapped_column(String(512))
    location: Mapped[str | None] = mapped_column(String(512))
    remote: Mapped[bool] = mapped_column(default=False)

    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(1024))

    salary_min: Mapped[float | None] = mapped_column(Float)
    salary_max: Mapped[float | None] = mapped_column(Float)
    salary_currency: Mapped[str | None] = mapped_column(String(8))

    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    raw: Mapped[dict] = mapped_column(JSON, default=dict)

    # Phase 3: cached embedding (list[float]) + which embedder produced it.
    embedding: Mapped[list | None] = mapped_column(JSON)
    embedding_model: Mapped[str | None] = mapped_column(String(128))
