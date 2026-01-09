"""
Custom application errors and exceptions.
"""
from typing import Any, Optional


class ResumeBuilderError(Exception):
    """Base exception for Resume Builder application."""
    
    def __init__(self, message: str, details: Optional[dict[str, Any]] = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


class ConfigurationError(ResumeBuilderError):
    """Raised when there's a configuration issue."""
    pass


class DatabaseError(ResumeBuilderError):
    """Raised when there's a database operation issue."""
    pass


class LLMError(ResumeBuilderError):
    """Raised when there's an LLM API issue."""
    pass


class ValidationError(ResumeBuilderError):
    """Raised when data validation fails."""
    pass


class NotFoundError(ResumeBuilderError):
    """Raised when a resource is not found."""
    pass


class ParsingError(ResumeBuilderError):
    """Raised when resume parsing fails."""
    pass
