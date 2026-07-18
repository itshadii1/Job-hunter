from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

# Kanban lifecycle. `closed` is a terminal bucket for withdrawn/expired roles.
APPLICATION_STATUSES = ("saved", "applied", "interviewing", "offer", "rejected", "closed")


class Application(Base):
    """A tracker card: one per (user, job).

    The card is the anchor for the whole application lifecycle — its status moves
    across the Kanban board, notes accumulate, a timeline of events is recorded,
    and any tailored documents generated for the job hang off it.
    """

    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_application_user_job"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)

    status: Mapped[str] = mapped_column(String(32), default="saved", index=True)
    notes: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Read-only side of the link — the job this card tracks. Serialized into
    # ApplicationOut so the UI has title/company/url without a second fetch.
    job: Mapped["Job"] = relationship(lazy="joined")  # noqa: F821

    events: Mapped[list["ApplicationEvent"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationEvent.created_at",
    )
    docs: Mapped[list["GeneratedDoc"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="GeneratedDoc.created_at.desc()",
    )


class ApplicationEvent(Base):
    """A single entry in an application's timeline (status change, note, doc gen)."""

    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32))  # created | status_change | note | doc_generated
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    application: Mapped["Application"] = relationship(back_populates="events")


class GeneratedDoc(Base):
    """A tailored document (resume or cover letter) generated for an application.

    Content is markdown. `ats_score` is a deterministic 0..100 keyword-coverage
    estimate of how well the document echoes the job's must-have skills.
    """

    __tablename__ = "generated_docs"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32), index=True)  # resume | cover_letter
    content: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(128))
    ats_score: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    application: Mapped["Application"] = relationship(back_populates="docs")
