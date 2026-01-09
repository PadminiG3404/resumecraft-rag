"""
SQLAlchemy ORM models for Job Description entities.
"""
from sqlalchemy import String, Integer, Text, JSON, Enum as SQLEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infra.db.base import Base, TimestampMixin, UUIDMixin
from app.domain.job import JobAnalysisStatus


class JobDescriptionModel(Base, UUIDMixin, TimestampMixin):
    """
    SQLAlchemy model for JobDescription table.
    """
    __tablename__ = "job_descriptions"
    
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        SQLEnum(JobAnalysisStatus),
        default=JobAnalysisStatus.PENDING,
        nullable=False
    )
    
    # Relationship to analysis
    analysis: Mapped["JobAnalysisModel"] = relationship(
        "JobAnalysisModel",
        back_populates="job_description",
        uselist=False,
        cascade="all, delete-orphan"
    )
    
    def __repr__(self) -> str:
        return f"<JobDescription(id={self.id}, role={self.role}, status={self.status})>"


class JobAnalysisModel(Base, UUIDMixin, TimestampMixin):
    """
    SQLAlchemy model for JobAnalysis table.
    """
    __tablename__ = "job_analyses"
    
    job_description_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("job_descriptions.id", ondelete="CASCADE"),
        nullable=False
    )
    role: Mapped[str] = mapped_column(String(255), nullable=False)
    seniority_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    hard_skills: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    soft_skills: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    tools: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    technologies: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    must_have: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    nice_to_have: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    years_of_experience: Mapped[int | None] = mapped_column(Integer, nullable=True)
    education_requirements: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    certifications: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    responsibilities: Mapped[list] = mapped_column(JSON, default=[], nullable=False)
    industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    meta_data: Mapped[dict] = mapped_column(JSON, default={}, nullable=False, name="metadata")
    
    # Relationship to job description
    job_description: Mapped["JobDescriptionModel"] = relationship(
        "JobDescriptionModel",
        back_populates="analysis"
    )
    
    def __repr__(self) -> str:
        return f"<JobAnalysis(id={self.id}, role={self.role})>"
