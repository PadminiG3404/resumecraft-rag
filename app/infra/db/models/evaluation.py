"""
Evaluation scores database model.
Stores human evaluation scores for generated content.
"""
from datetime import datetime
from sqlalchemy import String, Float, Text, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infra.db.base import Base, UUIDMixin, TimestampMixin


class EvaluationScoreModel(Base, UUIDMixin, TimestampMixin):
    """Human evaluation scores for generated sections."""
    
    __tablename__ = "evaluation_scores"
    
    section_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("generated_sections.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    generation_run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("generation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Human scores (1-5 scale)
    groundedness_score: Mapped[float] = mapped_column(Float, nullable=False)  # How well grounded in resume
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False)  # How relevant to job
    coherence_score: Mapped[float] = mapped_column(Float, nullable=False)  # How well structured/logical
    fluency_score: Mapped[float] = mapped_column(Float, nullable=False)  # How natural/readable
    
    # Overall score
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    
    # Optional feedback
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluator_id: Mapped[str | None] = mapped_column(String(100), nullable=True)  # Who provided the score
    
    # Relationships
    section: Mapped["GeneratedSectionModel"] = relationship(
        "GeneratedSectionModel",
        back_populates="evaluation_scores"
    )
    generation_run: Mapped["GenerationRunModel"] = relationship(
        "GenerationRunModel",
        back_populates="evaluation_scores"
    )
