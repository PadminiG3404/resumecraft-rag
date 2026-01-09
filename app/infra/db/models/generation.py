"""
SQLAlchemy ORM models for Generation entities.
"""
from sqlalchemy import String, Integer, Text, JSON, Enum as SQLEnum, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime

from app.infra.db.base import Base, TimestampMixin, UUIDMixin
from app.domain.generation import (
    GenerationMode,
    GenerationStatus,
    SectionType,
    ConfidenceScore
)


class GenerationRunModel(Base, UUIDMixin, TimestampMixin):
    """
    SQLAlchemy model for GenerationRun table.
    """
    __tablename__ = "generation_runs"
    
    resume_id: Mapped[str] = mapped_column(String(36), nullable=False)
    job_description_id: Mapped[str] = mapped_column(String(36), nullable=False)
    mode: Mapped[str] = mapped_column(
        SQLEnum(GenerationMode),
        default=GenerationMode.PROMPT_ONLY,
        nullable=False
    )
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(
        SQLEnum(GenerationStatus),
        default=GenerationStatus.PENDING,
        nullable=False
    )
    prompt_version: Mapped[str] = mapped_column(String(20), default="v1", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_data: Mapped[dict] = mapped_column(JSON, default={}, nullable=False, name="metadata")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    
    # Relationship to sections
    sections: Mapped[list["GeneratedSectionModel"]] = relationship(
        "GeneratedSectionModel",
        back_populates="generation_run",
        cascade="all, delete-orphan"
    )
    
    # Relationship to evaluation scores
    evaluation_scores: Mapped[list["EvaluationScoreModel"]] = relationship(
        "EvaluationScoreModel",
        back_populates="generation_run",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<GenerationRun(id={self.id}, mode={self.mode}, status={self.status})>"


class GeneratedSectionModel(Base, UUIDMixin, TimestampMixin):
    """
    SQLAlchemy model for GeneratedSection table.
    """
    __tablename__ = "generated_sections"
    
    generation_run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("generation_runs.id", ondelete="CASCADE"),
        nullable=False
    )
    section_type: Mapped[str] = mapped_column(
        SQLEnum(SectionType),
        nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[str] = mapped_column(
        SQLEnum(ConfidenceScore),
        default=ConfidenceScore.MEDIUM,
        nullable=False
    )
    source_chunks: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    meta_data: Mapped[dict] = mapped_column(JSON, default={}, nullable=False, name="metadata")
    
    # Relationship to generation run
    generation_run: Mapped["GenerationRunModel"] = relationship(
        "GenerationRunModel",
        back_populates="sections"
    )
    
    # Relationship to evaluation scores
    evaluation_scores: Mapped[list["EvaluationScoreModel"]] = relationship(
        "EvaluationScoreModel",
        back_populates="section",
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<GeneratedSection(id={self.id}, type={self.section_type})>"
