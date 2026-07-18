"""
Resume generation orchestrator service.
"""
import json
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger
from app.domain.generation import (
    GenerationRun,
    GeneratedSection,
    GenerationMode,
    GenerationStatus,
    SectionType,
    ConfidenceScore
)
from app.domain.job import JobAnalysis
from app.domain.resume import Resume
from app.infra.llm.openai_client import OpenAIClient
from app.infra.db.repositories.chunk_repo import ChunkRepository
from app.services.generation.prompt_loader import prompt_registry
from app.services.retrieval.engine import RetrievalEngine, EmbeddingService
from app.services.guardrails.assembler import ProvenanceAssembler, ProvenanceFormatter

logger = get_logger(__name__)


class GenerationOrchestrator:
    """
    Orchestrates resume generation using prompts and LLM.
    Supports both prompt-only and RAG-enabled modes.
    Includes groundedness verification via guardrails.
    """
    
    def __init__(
        self,
        retrieval_engine: Optional[RetrievalEngine] = None,
        embedding_service: Optional[EmbeddingService] = None,
        chunk_repo: Optional[ChunkRepository] = None,
        enable_guardrails: bool = True,
    ):
        self.llm_client = OpenAIClient()
        self.prompt_registry = prompt_registry
        self.retrieval_engine = retrieval_engine
        self.embedding_service = embedding_service
        self.chunk_repo = chunk_repo
        
        # Initialize guardrails
        self.enable_guardrails = enable_guardrails
        if enable_guardrails:
            self.provenance_assembler = ProvenanceAssembler(
                llm_client=self.llm_client,
                use_entailment=False,  # Can be enabled for stricter validation
            )
        else:
            self.provenance_assembler = None
        self.retrieval_engine = retrieval_engine
        self.embedding_service = embedding_service
        self.chunk_repo = chunk_repo
    
    async def generate_summary(
        self,
        resume: Resume,
        job_analysis: JobAnalysis,
        generation_run: GenerationRun,
    ) -> GeneratedSection:
        """
        Generate professional summary section.
        
        Args:
            resume: Resume entity
            job_analysis: Job analysis entity
            generation_run: Generation run entity
            
        Returns:
            GeneratedSection: Generated summary section
        """
        logger.info(f"Generating summary for run: {generation_run.id} (mode: {generation_run.mode})")
        
        # Format job analysis for prompt
        job_data = self._format_job_analysis(job_analysis)
        
        # Get resume content - parse from file if not cached
        resume_content = resume.parsed_text
        if not resume_content and resume.file_path:
            try:
                from app.services.ingestion.parser import PDFParser, DOCXParser
                from pathlib import Path
                
                file_path = Path(resume.file_path)
                if not file_path.exists():
                    logger.warning(f"Resume file not found: {resume.file_path}")
                    resume_content = "No resume content available"
                else:
                    if file_path.suffix.lower() == ".pdf":
                        parser = PDFParser()
                    elif file_path.suffix.lower() == ".docx":
                        parser = DOCXParser()
                    else:
                        resume_content = "No resume content available"
                        parser = None
                    
                    if parser:
                        parsed = await parser.parse(str(file_path))
                        resume_content = parsed.cleaned_text
                        logger.info(f"Parsed resume text length: {len(resume_content)}")
            except Exception as e:
                logger.warning(f"Failed to parse resume: {e}")
                resume_content = "No resume content available"
        
        if not resume_content:
            resume_content = "No resume content available"
        
        source_chunks = []
        
        # Use RAG if mode is RAG-enabled
        if generation_run.mode in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            resume_content, source_chunks = await self._retrieve_content_for_summary(
                resume.id,
                job_analysis,
            )
        
        # Load and format prompt
        prompt = self.prompt_registry.format_prompt(
            "summary",
            version=generation_run.prompt_version,
            job_analysis=job_data,
            resume_content=resume_content,
        )
        
        # Call LLM
        result = await self.llm_client.generate_json(
            prompt=prompt,
            temperature=settings.TEMPERATURE,
            max_tokens=settings.MAX_TOKENS,
            model=generation_run.model_name,
        )
        
        logger.info(f"LLM result keys: {list(result.keys())}")
        
        # Extract data
        summary_text = result.get("summary", "")
        confidence = result.get("confidence", "medium")
        
        logger.info(f"Extracted summary length: {len(summary_text)}, confidence: {confidence}")
        
        # Create section entity
        section = GeneratedSection(
            generation_run_id=generation_run.id,
            section_type=SectionType.SUMMARY,
            content=summary_text,
            confidence_score=ConfidenceScore(confidence),
            source_chunks=source_chunks,
            metadata={
                "source_references": result.get("source_references", []),
                "hallucination_check": result.get("hallucination_check", {}),
                "generation_mode": generation_run.mode,
            },
        )
        
        logger.info(f"Summary generated: {len(summary_text)} chars with {len(source_chunks)} source chunks")
        return section
    
    async def generate_skills(
        self,
        resume: Resume,
        job_analysis: JobAnalysis,
        generation_run: GenerationRun,
    ) -> GeneratedSection:
        """
        Generate skills section.
        
        Args:
            resume: Resume entity
            job_analysis: Job analysis entity
            generation_run: Generation run entity
            
        Returns:
            GeneratedSection: Generated skills section
        """
        logger.info(f"Generating skills for run: {generation_run.id} (mode: {generation_run.mode})")
        
        # Format job analysis for prompt
        job_data = self._format_job_analysis(job_analysis)
        
        # Get resume content
        resume_content = resume.parsed_text or "No resume content available"
        source_chunks = []
        
        # Use RAG if mode is RAG-enabled
        if generation_run.mode in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            resume_content, source_chunks = await self._retrieve_content_for_skills(
                resume.id,
                job_analysis,
            )
        
        # Load and format prompt
        prompt = self.prompt_registry.format_prompt(
            "skills",
            version=generation_run.prompt_version,
            job_analysis=job_data,
            resume_content=resume_content,
        )
        
        # Call LLM
        result = await self.llm_client.generate_json(
            prompt=prompt,
            temperature=settings.TEMPERATURE,
            max_tokens=settings.MAX_TOKENS,
            model=generation_run.model_name,
        )
        
        # Format skills as text
        skills_text = self._format_skills_output(result.get("skill_categories", []))
        
        # Create section entity
        section = GeneratedSection(
            generation_run_id=generation_run.id,
            section_type=SectionType.SKILLS,
            content=skills_text,
            confidence_score=ConfidenceScore.HIGH,
            source_chunks=source_chunks,
            metadata={
                "skill_categories": result.get("skill_categories", []),
                "hallucination_check": result.get("hallucination_check", {}),
                "generation_mode": generation_run.mode,
            },
        )
        
        logger.info(f"Skills generated: {len(skills_text)} chars with {len(source_chunks)} source chunks")
        return section
    
    async def generate_role_bullets(
        self,
        resume: Resume,
        job_analysis: JobAnalysis,
        generation_run: GenerationRun,
    ) -> GeneratedSection:
        """
        Generate role-specific bullet points.
        
        Args:
            resume: Resume entity
            job_analysis: Job analysis entity
            generation_run: Generation run entity
            
        Returns:
            GeneratedSection: Generated experience section
        """
        logger.info(f"Generating role bullets for run: {generation_run.id} (mode: {generation_run.mode})")
        
        # Format job analysis for prompt
        job_data = self._format_job_analysis(job_analysis)
        
        # Get resume content
        resume_content = resume.parsed_text or "No resume content available"
        source_chunks = []
        
        # Use RAG if mode is RAG-enabled
        if generation_run.mode in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            resume_content, source_chunks = await self._retrieve_content_for_bullets(
                resume.id,
                job_analysis,
            )
        
        # Load and format prompt
        prompt = self.prompt_registry.format_prompt(
            "role_bullets",
            version=generation_run.prompt_version,
            job_analysis=job_data,
            resume_content=resume_content,
        )
        
        # Call LLM
        result = await self.llm_client.generate_json(
            prompt=prompt,
            temperature=settings.TEMPERATURE,
            max_tokens=settings.MAX_TOKENS,
            model=generation_run.model_name,
        )
        
        # Format bullets as text
        bullets_text = self._format_bullets_output(result.get("roles", []))
        
        # Create section entity
        section = GeneratedSection(
            generation_run_id=generation_run.id,
            section_type=SectionType.EXPERIENCE,
            content=bullets_text,
            confidence_score=ConfidenceScore.MEDIUM,
            source_chunks=source_chunks,
            metadata={
                "roles": result.get("roles", []),
                "hallucination_check": result.get("hallucination_check", {}),
                "generation_mode": generation_run.mode,
            },
        )
        
        logger.info(f"Role bullets generated: {len(bullets_text)} chars with {len(source_chunks)} source chunks")
        return section
    
    def _format_job_analysis(self, job_analysis: JobAnalysis) -> str:
        """Format job analysis for prompt."""
        return f"""
Role: {job_analysis.role}
Seniority: {job_analysis.seniority_level or 'Not specified'}
Years of Experience: {job_analysis.years_of_experience or 'Not specified'}

Hard Skills: {', '.join(job_analysis.hard_skills)}
Soft Skills: {', '.join(job_analysis.soft_skills)}
Tools: {', '.join(job_analysis.tools)}
Technologies: {', '.join(job_analysis.technologies)}

Must Have: {', '.join(job_analysis.must_have)}
Nice to Have: {', '.join(job_analysis.nice_to_have)}

Responsibilities: {', '.join(job_analysis.responsibilities)}
Industry: {job_analysis.industry or 'Not specified'}
"""
    
    async def _retrieve_content_for_summary(
        self,
        resume_id: str,
        job_analysis: JobAnalysis,
    ) -> tuple[str, list[str]]:
        """
        Retrieve relevant resume chunks for summary generation.
        
        Returns:
            Tuple of (formatted_content, chunk_ids)
        """
        if not self.retrieval_engine or not self.embedding_service:
            logger.warning("Retrieval engine not configured, using full resume")
            return "", []
        
        # Generate query embedding from job analysis
        query_text = f"{job_analysis.role} {job_analysis.industry} {' '.join(job_analysis.hard_skills)}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        
        # Retrieve relevant chunks
        results = await self.retrieval_engine.retrieve_relevant_chunks(
            resume_id=resume_id,
            job_analysis=job_analysis,
            query_embedding=query_embedding,
            k=5,
        )
        
        # Format chunks
        content_lines = []
        chunk_ids = []
        
        for result in results:
            content_lines.append(f"[{result.chunk_type}] {result.content}")
            chunk_ids.append(result.chunk_id)
        
        formatted_content = "\n\n".join(content_lines)
        logger.info(f"Retrieved {len(results)} chunks for summary")
        
        return formatted_content, chunk_ids
    
    async def _retrieve_content_for_skills(
        self,
        resume_id: str,
        job_analysis: JobAnalysis,
    ) -> tuple[str, list[str]]:
        """
        Retrieve relevant resume chunks for skills generation.
        
        Returns:
            Tuple of (formatted_content, chunk_ids)
        """
        if not self.retrieval_engine or not self.embedding_service:
            logger.warning("Retrieval engine not configured, using full resume")
            return "", []
        
        # Generate query embedding from job skills
        query_text = f"{' '.join(job_analysis.hard_skills)} {' '.join(job_analysis.soft_skills)}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        
        # Retrieve skill-related chunks
        results = await self.retrieval_engine.retrieve_for_section(
            resume_id=resume_id,
            section_type="skill_chunk",
            query_embedding=query_embedding,
            k=10,
        )
        
        # Format chunks
        content_lines = []
        chunk_ids = []
        
        for result in results:
            content_lines.append(result.content)
            chunk_ids.append(result.chunk_id)
        
        formatted_content = " ".join(content_lines)
        logger.info(f"Retrieved {len(results)} skill chunks")
        
        return formatted_content, chunk_ids
    
    async def _retrieve_content_for_bullets(
        self,
        resume_id: str,
        job_analysis: JobAnalysis,
    ) -> tuple[str, list[str]]:
        """
        Retrieve relevant resume chunks for bullet generation.
        
        Returns:
            Tuple of (formatted_content, chunk_ids)
        """
        if not self.retrieval_engine or not self.embedding_service:
            logger.warning("Retrieval engine not configured, using full resume")
            return "", []
        
        # Generate query embedding from job requirements
        query_text = f"{job_analysis.role} {' '.join(job_analysis.responsibilities)} {' '.join(job_analysis.must_have)}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        
        # Retrieve experience-related chunks
        results = await self.retrieval_engine.retrieve_for_section(
            resume_id=resume_id,
            section_type="role_bullet",
            query_embedding=query_embedding,
            k=15,
        )
        
        # Format chunks with role/company context
        content_lines = []
        chunk_ids = []
        
        for result in results:
            prefix = f"{result.role} at {result.company}" if result.role and result.company else ""
            if prefix:
                content_lines.append(f"{prefix}: {result.content}")
            else:
                content_lines.append(result.content)
            chunk_ids.append(result.chunk_id)
        
        formatted_content = "\n".join(content_lines)
        logger.info(f"Retrieved {len(results)} experience chunks")
        
        return formatted_content, chunk_ids
    
    async def apply_guardrails(
        self,
        generated_text: str,
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> dict:
        """
        Apply guardrails to generated text.
        Performs claim extraction, evidence validation, and provenance assembly.
        
        Args:
            generated_text: Text to verify
            resume_chunks: Retrieved resume chunks
            chunk_ids: Chunk IDs
            
        Returns:
            dict: Grounded output with evidence and confidence
        """
        if not self.enable_guardrails or not self.provenance_assembler:
            logger.info("Guardrails disabled")
            return {
                "text": generated_text,
                "groundedness_check": "DISABLED",
            }
        
        try:
            # Split text into bullets if it contains them
            bullets = self._split_bullets(generated_text)
            
            if len(bullets) == 1:
                # Single bullet
                grounded = await self.provenance_assembler.assemble_bullet(
                    generated_text,
                    resume_chunks,
                    chunk_ids,
                )
                return grounded.to_dict()
            else:
                # Multiple bullets
                result = await self.provenance_assembler.assemble_section(
                    generated_text,
                    bullets,
                    resume_chunks,
                    chunk_ids,
                )
                return result
        
        except Exception as e:
            logger.error(f"Guardrails error: {e}")
            return {
                "text": generated_text,
                "groundedness_check": "ERROR",
                "error": str(e),
            }
    
    def _split_bullets(self, text: str) -> list[str]:
        """
        Split text into bullet points.
        
        Args:
            text: Text to split
            
        Returns:
            list[str]: Individual bullets
        """
        # Handle various bullet formats
        bullets = []
        lines = text.split("\n")
        
        for line in lines:
            line = line.strip()
            if line:
                # Remove bullet prefix
                line = line.lstrip("•-*→ ")
                if line:
                    bullets.append(line)
        
        return bullets if bullets else [text]
    
    def _format_skills_output(self, skill_categories: list) -> str:
        """Format skills output as readable text."""
        lines = []
        for category in skill_categories:
            cat_name = category.get("category", "")
            skills = category.get("skills", [])
            skill_names = [s.get("name", "") for s in skills]
            lines.append(f"{cat_name}: {', '.join(skill_names)}")
        
        return "\n".join(lines)
    
    def _format_bullets_output(self, roles: list) -> str:
        """Format role bullets as readable text."""
        lines = []
        for role in roles:
            role_title = role.get("role_title", "")
            company = role.get("company", "")
            lines.append(f"\n{role_title} - {company}")
            
            bullets = role.get("bullets", [])
            for bullet in bullets:
                text = bullet.get("text", "")
                lines.append(f"• {text}")
        
        return "\n".join(lines)
