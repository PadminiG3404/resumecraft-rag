"""
Job description domain models.
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import uuid4


class JobAnalysisStatus(str, Enum):
    """Job analysis processing status."""
    PENDING = "pending"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class JobDescription:
    """
    Job description entity with extracted requirements.
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    user_id: Optional[str] = None
    raw_text: str = ""
    company: Optional[str] = None
    role: Optional[str] = None
    status: JobAnalysisStatus = JobAnalysisStatus.PENDING
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class JobAnalysis:
    """
    Extracted and structured job requirements from JD.
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    job_description_id: str = ""
    role: str = ""
    seniority_level: Optional[str] = None
    hard_skills: list[str] = field(default_factory=list)
    soft_skills: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    technologies: list[str] = field(default_factory=list)
    must_have: list[str] = field(default_factory=list)
    nice_to_have: list[str] = field(default_factory=list)
    years_of_experience: Optional[int] = None
    education_requirements: list[str] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    responsibilities: list[str] = field(default_factory=list)
    industry: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
