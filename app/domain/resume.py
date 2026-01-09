"""
Resume domain models - pure Python dataclasses without persistence logic.
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import uuid4


class ResumeStatus(str, Enum):
    """Resume processing status."""
    UPLOADED = "uploaded"
    PARSING = "parsing"
    PARSED = "parsed"
    INDEXED = "indexed"
    ERROR = "error"


class ConfidenceLevel(str, Enum):
    """Confidence level for generated content."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class Resume:
    """
    Core resume entity representing an uploaded resume.
    
    Pure domain model - no database or infrastructure dependencies.
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    user_id: Optional[str] = None
    filename: str = ""
    file_path: str = ""
    file_size: int = 0
    file_type: str = ""  # pdf, docx
    status: ResumeStatus = ResumeStatus.UPLOADED
    parsed_text: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    error_message: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ResumeChunk:
    """
    Semantic chunk of resume content for RAG retrieval.
    
    Chunks are organized by role/experience rather than naive token splitting.
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    resume_id: str = ""
    content: str = ""
    chunk_type: str = ""  # role, education, skill, project, summary
    role: Optional[str] = None
    company: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    years_of_experience: Optional[float] = None
    metadata: dict = field(default_factory=dict)
    confidence_weight: float = 1.0
    embedding: Optional[list[float]] = None
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ExperienceEntry:
    """
    Structured work experience entry.
    """
    role: str
    company: str
    start_date: str
    end_date: Optional[str] = None
    is_current: bool = False
    responsibilities: list[str] = field(default_factory=list)
    achievements: list[str] = field(default_factory=list)
    technologies: list[str] = field(default_factory=list)
