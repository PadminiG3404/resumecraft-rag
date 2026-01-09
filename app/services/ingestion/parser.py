"""
Resume parsing service for PDF and DOCX extraction.
"""
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

from app.core.logging import get_logger
from app.core.errors import ParsingError

logger = get_logger(__name__)


@dataclass
class ParsedSection:
    """A parsed section of a resume."""
    section_type: str  # education, experience, skills, etc.
    content: str
    confidence: float  # 0.0-1.0
    start_line: int = 0
    end_line: int = 0


@dataclass
class ParsedResume:
    """Complete parsed resume with sections."""
    raw_text: str
    cleaned_text: str
    sections: list[ParsedSection] = field(default_factory=list)
    sections_json: dict = field(default_factory=dict)
    confidence: float = 0.8  # Overall confidence
    extraction_metadata: dict = field(default_factory=dict)


class BaseParser(ABC):
    """Abstract base class for resume parsers."""
    
    # Common section patterns
    SECTION_PATTERNS = {
        'experience': r'(?:work\s+)?(?:experience|employment|professional\s+experience|career)',
        'education': r'(?:education|academic|degrees?|certifications?)',
        'skills': r'(?:technical\s+)?(?:skills|competencies|technologies)',
        'projects': r'(?:projects?|portfolio)',
        'summary': r'(?:professional\s+)?(?:summary|objective|profile)',
    }
    
    @abstractmethod
    async def parse(self, file_path: str) -> ParsedResume:
        """Parse resume from file path."""
        pass
    
    def normalize_text(self, text: str) -> str:
        """Normalize resume text."""
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        # Remove special characters but keep basic punctuation
        text = re.sub(r'[\x00-\x08\x0B-\x0C\x0E-\x1F\x7F-\x9F]', '', text)
        return text.strip()
    
    def detect_sections(self, text: str) -> list[tuple[str, int, int]]:
        """
        Detect resume sections using pattern matching.
        
        Returns:
            List of (section_type, start_pos, end_pos)
        """
        sections = []
        lines = text.split('\n')
        
        for i, line in enumerate(lines):
            line_lower = line.lower().strip()
            
            for section_type, pattern in self.SECTION_PATTERNS.items():
                if re.search(pattern, line_lower):
                    sections.append((section_type, i, None))
                    break
        
        # Set end positions
        for i in range(len(sections) - 1):
            sections[i] = (sections[i][0], sections[i][1], sections[i + 1][1])
        
        if sections:
            sections[-1] = (sections[-1][0], sections[-1][1], len(lines))
        
        return sections


class PDFParser(BaseParser):
    """Parser for PDF files."""
    
    async def parse(self, file_path: str) -> ParsedResume:
        """Parse PDF resume."""
        try:
            import pdfplumber
        except ImportError:
            raise ParsingError("pdfplumber not installed. Install with: pip install pdfplumber")
        
        try:
            with pdfplumber.open(file_path) as pdf:
                raw_text = ""
                
                for page_num, page in enumerate(pdf.pages):
                    text = page.extract_text()
                    if text:
                        raw_text += text + "\n"
                
                if not raw_text.strip():
                    raise ParsingError("No text extracted from PDF")
                
                return self._process_text(raw_text)
                
        except Exception as e:
            logger.error(f"PDF parsing error: {e}")
            raise ParsingError(f"Failed to parse PDF: {str(e)}")
    
    def _process_text(self, raw_text: str) -> ParsedResume:
        """Process extracted text."""
        cleaned_text = self.normalize_text(raw_text)
        sections = self.detect_sections(cleaned_text)
        
        parsed_sections = []
        sections_json = {}
        
        for section_type, start, end in sections:
            if end is None:
                end = len(cleaned_text)
            
            content = cleaned_text[start:end].strip()
            
            parsed_sections.append(
                ParsedSection(
                    section_type=section_type,
                    content=content,
                    confidence=0.85,
                    start_line=start,
                    end_line=end,
                )
            )
            
            sections_json[section_type] = {
                "content": content[:500],  # Truncate for JSON
                "confidence": 0.85,
            }
        
        return ParsedResume(
            raw_text=raw_text,
            cleaned_text=cleaned_text,
            sections=parsed_sections,
            sections_json=sections_json,
            confidence=0.8,
            extraction_metadata={"source": "pdf", "pages": len(raw_text.split('\n')) // 30},
        )


class DOCXParser(BaseParser):
    """Parser for DOCX files."""
    
    async def parse(self, file_path: str) -> ParsedResume:
        """Parse DOCX resume."""
        try:
            from docx import Document  # type: ignore
        except ImportError:
            raise ParsingError("python-docx not installed. Install with: pip install python-docx")
        
        try:
            doc = Document(file_path)
            raw_text = ""
            
            # Extract from paragraphs
            for para in doc.paragraphs:
                if para.text.strip():
                    raw_text += para.text + "\n"
            
            # Extract from tables
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join([cell.text for cell in row.cells])
                    if row_text.strip():
                        raw_text += row_text + "\n"
            
            if not raw_text.strip():
                raise ParsingError("No text extracted from DOCX")
            
            return self._process_text(raw_text)
            
        except Exception as e:
            logger.error(f"DOCX parsing error: {e}")
            raise ParsingError(f"Failed to parse DOCX: {str(e)}")
    
    def _process_text(self, raw_text: str) -> ParsedResume:
        """Process extracted text."""
        cleaned_text = self.normalize_text(raw_text)
        sections = self.detect_sections(cleaned_text)
        
        parsed_sections = []
        sections_json = {}
        
        for section_type, start, end in sections:
            if end is None:
                end = len(cleaned_text)
            
            content = cleaned_text[start:end].strip()
            
            parsed_sections.append(
                ParsedSection(
                    section_type=section_type,
                    content=content,
                    confidence=0.8,
                    start_line=start,
                    end_line=end,
                )
            )
            
            sections_json[section_type] = {
                "content": content[:500],
                "confidence": 0.8,
            }
        
        return ParsedResume(
            raw_text=raw_text,
            cleaned_text=cleaned_text,
            sections=parsed_sections,
            sections_json=sections_json,
            confidence=0.8,
            extraction_metadata={"source": "docx"},
        )


class ParsingService:
    """Service for parsing resumes in various formats."""
    
    def __init__(self):
        self.pdf_parser = PDFParser()
        self.docx_parser = DOCXParser()
    
    async def parse_file(self, file_path: str, file_type: str) -> ParsedResume:
        """
        Parse resume file based on type.
        
        Args:
            file_path: Path to resume file
            file_type: File type (pdf or docx)
            
        Returns:
            ParsedResume: Parsed resume data
        """
        file_type = file_type.lower()
        
        if file_type == "pdf":
            return await self.pdf_parser.parse(file_path)
        elif file_type == "docx":
            return await self.docx_parser.parse(file_path)
        else:
            raise ParsingError(f"Unsupported file type: {file_type}")
