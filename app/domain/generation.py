"""
Resume generation domain models.
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import uuid4


class GenerationMode(str, Enum):
    """Generation mode for resume creation."""
    PROMPT_ONLY = "prompt_only"
    RAG_4O = "rag_4o"
    RAG_MINI = "rag_mini"


class GenerationStatus(str, Enum):
    """Generation run status."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


class SectionType(str, Enum):
    """Types of resume sections that can be generated."""
    SUMMARY = "summary"
    EXPERIENCE = "experience"
    SKILLS = "skills"
    EDUCATION = "education"
    PROJECTS = "projects"
    CERTIFICATIONS = "certifications"


class ConfidenceScore(str, Enum):
    """Confidence in generated content."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class GenerationRun:
    """
    A complete resume generation session.
    
    Tracks all metadata about a generation attempt including
    mode, model, prompts used, and traceability.
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    resume_id: str = ""
    job_description_id: str = ""
    mode: GenerationMode = GenerationMode.PROMPT_ONLY
    model_name: str = "gpt-4o-mini"
    status: GenerationStatus = GenerationStatus.PENDING
    prompt_version: str = "v1"
    error_message: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None


@dataclass
class GeneratedSection:
    """
    A single generated resume section with provenance tracking.
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    generation_run_id: str = ""
    section_type: SectionType = SectionType.SUMMARY
    content: str = ""
    confidence_score: ConfidenceScore = ConfidenceScore.MEDIUM
    source_chunks: list[str] = field(default_factory=list)  # IDs of ResumeChunks used
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class GeneratedBullet:
    """
    Individual bullet point with source traceability.
    
    Each bullet tracks:
    - The original resume chunk it came from
    - Confidence in the content
    - Whether it contains numbers/metrics
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    section_id: str = ""
    text: str = ""
    source_chunk_id: Optional[str] = None
    confidence: ConfidenceScore = ConfidenceScore.MEDIUM
    contains_metric: bool = False
    verified: bool = False
    hallucination_risk: str = "low"  # low, medium, high
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ProvenanceTrace:
    """
    Detailed provenance for a piece of generated content.
    
    Enables complete traceability from generated text back to source.
    """
    generated_text: str
    source_chunk_id: str
    source_text: str
    similarity_score: float
    reasoning: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
