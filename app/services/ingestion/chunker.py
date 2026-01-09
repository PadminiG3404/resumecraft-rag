"""
Semantic chunking strategy for resume content.
Role-aware and context-preserving chunking.
"""
import re
from dataclasses import dataclass
from typing import Optional

from app.core.logging import get_logger
from app.domain.resume import ResumeChunk

logger = get_logger(__name__)


@dataclass
class ChunkingConfig:
    """Configuration for chunking strategy."""
    min_chunk_length: int = 50
    max_chunk_length: int = 500
    preserve_context: bool = True
    include_metadata: bool = True


class SemanticChunker:
    """
    Role-aware semantic chunking strategy.
    Chunks by experience roles, skills, education, etc.
    """
    
    # Regex patterns for identifying chunks
    EXPERIENCE_HEADER_PATTERN = re.compile(
        r'^([A-Z][A-Za-z\s]+(?:Engineer|Developer|Manager|Lead|Analyst|Architect|Manager|Director|VP|Officer|Specialist|Consultant|Coordinator))',
        re.MULTILINE
    )
    
    BULLET_PATTERN = re.compile(r'^\s*[\•\-\*]\s+(.+)$', re.MULTILINE)
    SKILL_SEPARATOR_PATTERN = re.compile(r'[\s,;:]+')
    
    def __init__(self, config: Optional[ChunkingConfig] = None):
        self.config = config or ChunkingConfig()
    
    def chunk_resume(
        self,
        resume_id: str,
        cleaned_text: str,
        sections: dict
    ) -> list[ResumeChunk]:
        """
        Chunk resume content semantically.
        
        Args:
            resume_id: Resume ID
            cleaned_text: Cleaned resume text
            sections: Dictionary of sections with their content
            
        Returns:
            list[ResumeChunk]: List of semantic chunks
        """
        chunks = []
        
        # Process each section
        for section_type, section_content in sections.items():
            if section_type == "experience":
                chunks.extend(self._chunk_experience(resume_id, section_content))
            elif section_type == "education":
                chunks.extend(self._chunk_education(resume_id, section_content))
            elif section_type == "skills":
                chunks.extend(self._chunk_skills(resume_id, section_content))
            else:
                chunks.extend(self._chunk_generic(resume_id, section_type, section_content))
        
        logger.info(f"Created {len(chunks)} chunks for resume {resume_id}")
        return chunks
    
    def _chunk_experience(self, resume_id: str, content: str) -> list[ResumeChunk]:
        """Chunk experience section into role blocks."""
        chunks = []
        lines = content.split('\n')
        
        current_role = None
        current_company = None
        current_dates = None
        role_content_lines = []
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if this is a role header
            role_match = re.match(
                r'^([^|]+?(?:Engineer|Developer|Manager|Lead|Analyst|Architect|Director|Specialist|Consultant).*?)(?:\s*\|?\s*(.+?))?(?:\s*\((.+?)\))?$',
                line
            )
            
            if role_match and len(role_match.groups()[0]) > 5:
                # Save previous role chunk
                if current_role and role_content_lines:
                    chunk = self._create_experience_chunk(
                        resume_id,
                        current_role,
                        current_company,
                        current_dates,
                        role_content_lines
                    )
                    chunks.append(chunk)
                
                current_role = role_match.group(1).strip()
                current_company = role_match.group(2).strip() if role_match.group(2) else None
                current_dates = role_match.group(3).strip() if role_match.group(3) else None
                role_content_lines = []
            
            else:
                # Check if this is a bullet point
                bullet_match = self.BULLET_PATTERN.match(line)
                if bullet_match:
                    # Add bullet to current role
                    bullet_text = bullet_match.group(1)
                    
                    # Each bullet = one chunk
                    chunk = ResumeChunk(
                        resume_id=resume_id,
                        chunk_type="role_bullet",
                        content=bullet_text,
                        role=current_role,
                        company=current_company,
                        confidence_weight=0.9,
                        metadata={
                            "source": "experience",
                            "is_bullet": True,
                            "dates": current_dates,
                        }
                    )
                    chunks.append(chunk)
                
                elif current_role:
                    role_content_lines.append(line)
        
        # Save last role
        if current_role and role_content_lines:
            chunk = self._create_experience_chunk(
                resume_id,
                current_role,
                current_company,
                current_dates,
                role_content_lines
            )
            chunks.append(chunk)
        
        return chunks
    
    def _create_experience_chunk(
        self,
        resume_id: str,
        role: str,
        company: Optional[str],
        dates: Optional[str],
        content_lines: list[str]
    ) -> ResumeChunk:
        """Create a structured experience chunk."""
        content = "\n".join(content_lines)
        
        # Parse dates for years of experience
        years = self._parse_years(dates)
        
        return ResumeChunk(
            resume_id=resume_id,
            chunk_type="role_header",
            content=content,
            role=role,
            company=company,
            years_of_experience=years,
            confidence_weight=0.85,
            metadata={
                "source": "experience",
                "dates": dates,
                "is_header": True,
            }
        )
    
    def _chunk_education(self, resume_id: str, content: str) -> list[ResumeChunk]:
        """Chunk education section."""
        chunks = []
        lines = [l.strip() for l in content.split('\n') if l.strip()]
        
        current_entry = []
        
        for line in lines:
            if any(keyword in line.lower() for keyword in ['degree', 'bachelor', 'master', 'phd', 'diploma']):
                if current_entry:
                    chunk_content = "\n".join(current_entry)
                    chunks.append(ResumeChunk(
                        resume_id=resume_id,
                        chunk_type="education",
                        content=chunk_content,
                        confidence_weight=0.85,
                        metadata={"source": "education"}
                    ))
                    current_entry = []
                current_entry.append(line)
            elif current_entry:
                current_entry.append(line)
        
        if current_entry:
            chunk_content = "\n".join(current_entry)
            chunks.append(ResumeChunk(
                resume_id=resume_id,
                chunk_type="education",
                content=chunk_content,
                confidence_weight=0.85,
                metadata={"source": "education"}
            ))
        
        return chunks
    
    def _chunk_skills(self, resume_id: str, content: str) -> list[ResumeChunk]:
        """Chunk skills section into individual skills or categories."""
        chunks = []
        lines = [l.strip() for l in content.split('\n') if l.strip()]
        
        current_category = None
        
        for line in lines:
            # Check if this is a category header
            if ':' in line and not any(c in line for c in ['(', ')', '[', ']']):
                parts = line.split(':')
                if len(parts[0]) < 50:  # Likely a category
                    current_category = parts[0].strip()
                    if len(parts) > 1:
                        skills_text = parts[1].strip()
                        if skills_text:
                            chunk = ResumeChunk(
                                resume_id=resume_id,
                                chunk_type="skills",
                                content=skills_text,
                                confidence_weight=0.9,
                                metadata={
                                    "source": "skills",
                                    "category": current_category,
                                }
                            )
                            chunks.append(chunk)
            elif current_category and line:
                # Skills under current category
                chunk = ResumeChunk(
                    resume_id=resume_id,
                    chunk_type="skills",
                    content=line,
                    confidence_weight=0.9,
                    metadata={
                        "source": "skills",
                        "category": current_category,
                    }
                )
                chunks.append(chunk)
        
        return chunks
    
    def _chunk_generic(
        self,
        resume_id: str,
        section_type: str,
        content: str
    ) -> list[ResumeChunk]:
        """Generic chunking for unknown sections."""
        chunks = []
        
        # Split by paragraphs
        paragraphs = [p.strip() for p in content.split('\n\n') if p.strip()]
        
        for para in paragraphs:
            if len(para) >= self.config.min_chunk_length:
                chunk = ResumeChunk(
                    resume_id=resume_id,
                    chunk_type=section_type,
                    content=para,
                    confidence_weight=0.75,
                    metadata={"source": section_type}
                )
                chunks.append(chunk)
        
        return chunks
    
    def _parse_years(self, date_string: Optional[str]) -> Optional[float]:
        """Parse years of experience from date range."""
        if not date_string:
            return None
        
        # Simple pattern matching for years
        year_pattern = r'(\d{4})'
        years = re.findall(year_pattern, date_string)
        
        if len(years) >= 2:
            try:
                start_year = int(years[0])
                end_year = int(years[-1])
                return float(end_year - start_year)
            except (ValueError, IndexError):
                return None
        
        return None
