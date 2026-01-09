"""
SQLAlchemy ORM models for Resume chunks (RAG).
"""
from sqlalchemy import String, Integer, Text, JSON, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db.base import Base, TimestampMixin, UUIDMixin


class ResumeChunkModel(Base, UUIDMixin, TimestampMixin):
    """
    SQLAlchemy model for ResumeChunk table.
    Semantic chunks of resume content for RAG retrieval.
    """
    __tablename__ = "resume_chunks"
    
    resume_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    chunk_type: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    years_of_experience: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    meta_data: Mapped[dict] = mapped_column(JSON, default={}, nullable=False, name="metadata")
    embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    
    # Indexes for querying
    __table_args__ = (
        # Index for common queries
        {
            'sqlite_autoincrement': True
        },
    )
    
    def __repr__(self) -> str:
        return f"<ResumeChunk(id={self.id}, type={self.chunk_type}, resume={self.resume_id})>"
