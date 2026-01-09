"""
Resume export service for generating ATS-safe PDF/DOCX resumes.
Supports multiple templates and preserves provenance internally.
"""
from dataclasses import dataclass
from enum import Enum
from typing import Optional
from datetime import datetime
import io

from app.core.logging import get_logger
from app.domain.generation import GeneratedSection, SectionType

logger = get_logger(__name__)


class ExportFormat(str, Enum):
    """Supported export formats."""
    PDF = "pdf"
    DOCX = "docx"


class TemplateStyle(str, Enum):
    """ATS-safe template styles."""
    CLASSIC = "classic"  # Simple, single column
    MODERN = "modern"    # Clean with subtle styling
    MINIMAL = "minimal"  # Extremely simple, max ATS compatibility


@dataclass
class ResumeExportData:
    """
    Data structure for resume export.
    """
    personal_info: dict
    sections: list[GeneratedSection]
    metadata: dict  # Includes provenance, warnings, confidence
    
    @classmethod
    def from_generation_run(
        cls,
        personal_info: dict,
        sections: list[GeneratedSection],
        run_metadata: dict,
    ) -> "ResumeExportData":
        """Create from generation run data."""
        return cls(
            personal_info=personal_info,
            sections=sections,
            metadata=run_metadata,
        )


class DOCXExporter:
    """
    Export resume to DOCX format using python-docx.
    """
    
    def __init__(self, template_style: TemplateStyle = TemplateStyle.CLASSIC):
        self.template_style = template_style
    
    def export(self, data: ResumeExportData) -> bytes:
        """
        Export resume to DOCX.
        
        Args:
            data: Resume data to export
            
        Returns:
            bytes: DOCX file content
        """
        try:
            from docx import Document  # type: ignore
            from docx.shared import Pt, RGBColor  # type: ignore
            from docx.enum.text import WD_ALIGN_PARAGRAPH  # type: ignore
        except ImportError:
            logger.error("python-docx not installed")
            raise ImportError("python-docx is required for DOCX export")
        
        doc = Document()
        
        # Apply template style
        self._apply_template_style(doc)
        
        # Add personal info header
        self._add_personal_info(doc, data.personal_info)
        
        # Add sections
        for section in data.sections:
            self._add_section(doc, section)
        
        # Add metadata footer (internal, not visible)
        self._add_provenance_metadata(doc, data.metadata)
        
        # Save to bytes
        buffer = io.BytesIO()
        doc.save(buffer)
        buffer.seek(0)
        
        logger.info(f"Exported resume to DOCX ({self.template_style})")
        return buffer.getvalue()
    
    def _apply_template_style(self, doc):
        """Apply ATS-safe styling to document."""
        from docx.shared import Pt  # type: ignore
        
        # Set default font (ATS-safe fonts)
        style = doc.styles['Normal']
        font = style.font
        
        if self.template_style == TemplateStyle.CLASSIC:
            font.name = 'Arial'
            font.size = Pt(11)
        elif self.template_style == TemplateStyle.MODERN:
            font.name = 'Calibri'
            font.size = Pt(11)
        else:  # MINIMAL
            font.name = 'Times New Roman'
            font.size = Pt(12)
    
    def _add_personal_info(self, doc, personal_info: dict):
        """Add personal information header."""
        from docx.shared import Pt  # type: ignore
        from docx.enum.text import WD_ALIGN_PARAGRAPH  # type: ignore
        
        # Name
        name = personal_info.get("name", "")
        if name:
            p = doc.add_paragraph(name)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.runs[0]
            run.font.size = Pt(18)
            run.font.bold = True
        
        # Contact info
        contact_parts = []
        if personal_info.get("email"):
            contact_parts.append(personal_info["email"])
        if personal_info.get("phone"):
            contact_parts.append(personal_info["phone"])
        if personal_info.get("location"):
            contact_parts.append(personal_info["location"])
        
        if contact_parts:
            p = doc.add_paragraph(" | ".join(contact_parts))
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.runs[0]
            run.font.size = Pt(10)
        
        # LinkedIn/Website
        if personal_info.get("linkedin"):
            p = doc.add_paragraph(personal_info["linkedin"])
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.runs[0]
            run.font.size = Pt(10)
        
        doc.add_paragraph()  # Spacer
    
    def _add_section(self, doc, section: GeneratedSection):
        """Add a resume section."""
        from docx.shared import Pt  # type: ignore
        
        # Section title
        section_title = self._format_section_title(section.section_type)
        p = doc.add_paragraph(section_title)
        run = p.runs[0]
        run.font.size = Pt(14)
        run.font.bold = True
        
        # Add horizontal line for some styles
        if self.template_style == TemplateStyle.MODERN:
            doc.add_paragraph("_" * 60)
        
        # Section content
        content = section.content or ""
        
        # Format based on section type
        if section.section_type == SectionType.EXPERIENCE:
            self._add_experience_section(doc, content)
        elif section.section_type == SectionType.SKILLS:
            self._add_skills_section(doc, content)
        else:
            # Summary or other
            if content:
                doc.add_paragraph(content)
        
        doc.add_paragraph()  # Spacer
    
    def _add_experience_section(self, doc, content: str):
        """Add experience section with bullets."""
        from docx.shared import Pt  # type: ignore
        
        if not content:
            return
        
        lines = content.split("\n")
        current_role = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if it's a role header (no bullet)
            if not line.startswith("•") and not line.startswith("-"):
                # Role header
                p = doc.add_paragraph(line)
                run = p.runs[0]
                run.font.bold = True
                current_role = line
            else:
                # Bullet point
                bullet_text = line.lstrip("•-*→ ")
                doc.add_paragraph(bullet_text, style='List Bullet')
    
    def _add_skills_section(self, doc, content: str):
        """Add skills section."""
        if not content:
            return
        
        lines = content.split("\n")
        
        for line in lines:
            line = line.strip()
            if line:
                doc.add_paragraph(line)
    
    def _add_provenance_metadata(self, doc, metadata: dict):
        """
        Add provenance metadata as document properties (internal only).
        Not visible in rendered document but preserved in file.
        """
        core_props = doc.core_properties
        
        # Add metadata to document properties
        core_props.comments = f"Generated by Resume Builder - Run ID: {metadata.get('generation_run_id', 'N/A')}"
        core_props.subject = f"Confidence: {metadata.get('avg_confidence', 'N/A')}"
        core_props.keywords = f"Grounding: {metadata.get('grounding_rate', 'N/A')}%"
    
    def _format_section_title(self, section_type: SectionType) -> str:
        """Format section title."""
        mapping = {
            SectionType.SUMMARY: "PROFESSIONAL SUMMARY",
            SectionType.EXPERIENCE: "PROFESSIONAL EXPERIENCE",
            SectionType.SKILLS: "TECHNICAL SKILLS",
            SectionType.EDUCATION: "EDUCATION",
            SectionType.PROJECTS: "PROJECTS",
        }
        return mapping.get(section_type, section_type.value.upper())


class PDFExporter:
    """
    Export resume to PDF format using ReportLab.
    """
    
    def __init__(self, template_style: TemplateStyle = TemplateStyle.CLASSIC):
        self.template_style = template_style
    
    def export(self, data: ResumeExportData) -> bytes:
        """
        Export resume to PDF.
        
        Args:
            data: Resume data to export
            
        Returns:
            bytes: PDF file content
        """
        try:
            from reportlab.lib.pagesizes import letter  # type: ignore
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle  # type: ignore
            from reportlab.lib.units import inch  # type: ignore
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak  # type: ignore
            from reportlab.lib.enums import TA_CENTER, TA_LEFT  # type: ignore
        except ImportError:
            logger.error("reportlab not installed")
            raise ImportError("reportlab is required for PDF export")
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=0.75*inch,
            leftMargin=0.75*inch,
            topMargin=0.75*inch,
            bottomMargin=0.75*inch,
        )
        
        story = []
        styles = getSampleStyleSheet()
        
        # Custom styles
        self._create_custom_styles(styles)
        
        # Add personal info
        story.extend(self._add_personal_info_pdf(data.personal_info, styles))
        
        # Add sections
        for section in data.sections:
            story.extend(self._add_section_pdf(section, styles))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        
        logger.info(f"Exported resume to PDF ({self.template_style})")
        return buffer.getvalue()
    
    def _create_custom_styles(self, styles):
        """Create custom ATS-safe styles."""
        from reportlab.lib.styles import ParagraphStyle  # type: ignore
        from reportlab.lib.enums import TA_CENTER, TA_LEFT  # type: ignore
        
        # Name style
        styles.add(ParagraphStyle(
            name='Name',
            parent=styles['Heading1'],
            fontSize=18,
            alignment=TA_CENTER,
            spaceAfter=6,
        ))
        
        # Contact style
        styles.add(ParagraphStyle(
            name='Contact',
            parent=styles['Normal'],
            fontSize=10,
            alignment=TA_CENTER,
            spaceAfter=12,
        ))
        
        # Section heading
        styles.add(ParagraphStyle(
            name='SectionHeading',
            parent=styles['Heading2'],
            fontSize=14,
            spaceAfter=6,
        ))
        
        # Role heading
        styles.add(ParagraphStyle(
            name='RoleHeading',
            parent=styles['Normal'],
            fontSize=11,
            spaceAfter=3,
        ))
    
    def _add_personal_info_pdf(self, personal_info: dict, styles) -> list:
        """Add personal info to PDF story."""
        from reportlab.platypus import Paragraph, Spacer  # type: ignore
        from reportlab.lib.units import inch  # type: ignore
        
        elements = []
        
        # Name
        name = personal_info.get("name", "")
        if name:
            elements.append(Paragraph(name, styles['Name']))
        
        # Contact
        contact_parts = []
        if personal_info.get("email"):
            contact_parts.append(personal_info["email"])
        if personal_info.get("phone"):
            contact_parts.append(personal_info["phone"])
        if personal_info.get("location"):
            contact_parts.append(personal_info["location"])
        
        if contact_parts:
            elements.append(Paragraph(" | ".join(contact_parts), styles['Contact']))
        
        if personal_info.get("linkedin"):
            elements.append(Paragraph(personal_info["linkedin"], styles['Contact']))
        
        elements.append(Spacer(1, 0.2*inch))
        
        return elements
    
    def _add_section_pdf(self, section: GeneratedSection, styles) -> list:
        """Add section to PDF story."""
        from reportlab.platypus import Paragraph, Spacer  # type: ignore
        from reportlab.lib.units import inch  # type: ignore
        
        elements = []
        
        # Section title
        section_title = self._format_section_title(section.section_type)
        elements.append(Paragraph(section_title, styles['SectionHeading']))
        
        # Content
        content = section.content or ""
        if not content:
            elements.append(Spacer(1, 0.2*inch))
            return elements
        
        lines = content.split("\n")
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if bullet
            if line.startswith("•") or line.startswith("-"):
                bullet_text = "• " + line.lstrip("•-*→ ")
                elements.append(Paragraph(bullet_text, styles['Normal']))
            else:
                elements.append(Paragraph(line, styles['Normal']))
        
        elements.append(Spacer(1, 0.2*inch))
        
        return elements
    
    def _format_section_title(self, section_type: SectionType) -> str:
        """Format section title."""
        mapping = {
            SectionType.SUMMARY: "PROFESSIONAL SUMMARY",
            SectionType.EXPERIENCE: "PROFESSIONAL EXPERIENCE",
            SectionType.SKILLS: "TECHNICAL SKILLS",
            SectionType.EDUCATION: "EDUCATION",
            SectionType.PROJECTS: "PROJECTS",
        }
        return mapping.get(section_type, section_type.value.upper())


class ResumeExportService:
    """
    Main resume export service.
    """
    
    def __init__(self):
        self.exporters = {
            ExportFormat.DOCX: DOCXExporter,
            ExportFormat.PDF: PDFExporter,
        }
    
    def export_resume(
        self,
        data: ResumeExportData,
        format: ExportFormat,
        template_style: TemplateStyle = TemplateStyle.CLASSIC,
    ) -> bytes:
        """
        Export resume in specified format.
        
        Args:
            data: Resume data
            format: Export format (PDF/DOCX)
            template_style: Template style to use
            
        Returns:
            bytes: Exported file content
        """
        exporter_class = self.exporters.get(format)
        if not exporter_class:
            raise ValueError(f"Unsupported format: {format}")
        
        exporter = exporter_class(template_style=template_style)
        return exporter.export(data)
    
    def get_filename(
        self,
        personal_info: dict,
        format: ExportFormat,
    ) -> str:
        """
        Generate filename for export.
        
        Args:
            personal_info: Personal information
            format: Export format
            
        Returns:
            str: Filename
        """
        name = personal_info.get("name", "Resume")
        # Sanitize name
        name = name.replace(" ", "_")
        timestamp = datetime.now().strftime("%Y%m%d")
        
        return f"{name}_Resume_{timestamp}.{format.value}"
