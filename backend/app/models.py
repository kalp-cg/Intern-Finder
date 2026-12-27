from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, func, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# filtered = failed my rules. rejected = the company said no.
STATUSES = ("found", "filtered", "skipped", "drafted", "approved", "sent", "replied", "interview", "rejected")


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), dict: JSONB, list: JSONB}


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("source", "board"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    source: Mapped[str]
    board: Mapped[str]
    yc: Mapped[bool] = mapped_column(default=False)
    active: Mapped[bool] = mapped_column(default=True)
    last_checked_at: Mapped[datetime | None]
    last_error: Mapped[str | None]


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"))
    company_name: Mapped[str]
    source: Mapped[str]
    external_id: Mapped[str]
    dedupe_key: Mapped[str] = mapped_column(unique=True)
    url: Mapped[str | None]
    title: Mapped[str]
    location: Mapped[str]
    description: Mapped[str]
    role_type: Mapped[str | None]
    stipend_text: Mapped[str | None]
    stipend_inr: Mapped[int | None]  # per month; None means unknown
    flags: Mapped[list] = mapped_column(default=list)
    status: Mapped[str] = mapped_column(index=True)
    filter_reason: Mapped[str | None]
    applied_via: Mapped[str | None]
    website: Mapped[str | None]
    contact_email: Mapped[str | None]  # published by the company, never guessed
    contact_checked_at: Mapped[datetime | None]
    score_attempts: Mapped[int] = mapped_column(default=0)
    posted_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    score: Mapped["Score | None"] = relationship(back_populates="job")
    draft: Mapped["Draft | None"] = relationship(back_populates="job")
    events: Mapped[list["Event"]] = relationship(order_by="Event.id")


class Score(Base):
    __tablename__ = "scores"

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    score: Mapped[int]
    reasons: Mapped[list]
    missing_skills: Mapped[list]
    model: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    job: Mapped[Job] = relationship(back_populates="score")


class Draft(Base):
    __tablename__ = "drafts"

    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    to_email: Mapped[str | None]
    subject: Mapped[str]
    body: Mapped[str]
    todo: Mapped[list] = mapped_column(default=list)  # what the post asks for that my profile does not have
    attach_resume: Mapped[bool] = mapped_column(default=True, server_default=true())
    model: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    sent_at: Mapped[datetime | None]
    message_id: Mapped[str | None]

    job: Mapped[Job] = relationship(back_populates="draft")


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    text: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[dict]
