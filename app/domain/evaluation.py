"""
Evaluation domain models.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from uuid import uuid4


@dataclass
class EvaluationScore:
    """
    Human evaluation score for a generated section.
    
    Captures human judgment on:
    - Groundedness: How well the content is supported by the resume
    - Relevance: How relevant the content is to the job requirements
    - Coherence: How well-structured and logical the content is
    - Fluency: How natural and readable the content is
    """
    id: str = field(default_factory=lambda: str(uuid4()))
    section_id: str = ""
    generation_run_id: str = ""
    
    # Scores on 1-5 scale
    groundedness_score: float = 3.0
    relevance_score: float = 3.0
    coherence_score: float = 3.0
    fluency_score: float = 3.0
    
    # Overall score (optional, can be calculated)
    overall_score: Optional[float] = None
    
    # Optional feedback
    comments: Optional[str] = None
    evaluator_id: Optional[str] = None
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    
    def calculate_overall_score(self) -> float:
        """Calculate overall score as average of all dimensions."""
        return (
            self.groundedness_score +
            self.relevance_score +
            self.coherence_score +
            self.fluency_score
        ) / 4.0
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "section_id": self.section_id,
            "generation_run_id": self.generation_run_id,
            "groundedness_score": self.groundedness_score,
            "relevance_score": self.relevance_score,
            "coherence_score": self.coherence_score,
            "fluency_score": self.fluency_score,
            "overall_score": self.overall_score or self.calculate_overall_score(),
            "comments": self.comments,
            "evaluator_id": self.evaluator_id,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
