"""
SQLAlchemy ORM model for Resume entity.
"""
from sqlalchemy import String, Integer, Text, Enum as SQLEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db.base import Base, TimestampMixin, UUIDMixin
from app.domain.resume import ResumeStatus


class ResumeModel(Base, UUIDMixin, TimestampMixin):
    """
    SQLAlchemy model for Resume table.
    """
    __tablename__ = "resumes"
    
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(
        SQLEnum(ResumeStatus),
        default=ResumeStatus.UPLOADED,
        nullable=False
    )
    parsed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta_data: Mapped[dict] = mapped_column(JSON, default={}, nullable=False, name="metadata")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    
    def __repr__(self) -> str:
        return f"<Resume(id={self.id}, filename={self.filename}, status={self.status})>"
