"""
Resume generation orchestrator service.
"""
import json
from pathlib import Path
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
from app.services.guardrails.checker import GuardrailsChecker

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
            self.guardrails_checker = GuardrailsChecker(
                enforce_numbers=True,
                enforce_certifications=True,
                enforce_metrics=True,
            )
        else:
            self.provenance_assembler = None
            self.guardrails_checker = None
        self.retrieval_engine = retrieval_engine
        self.embedding_service = embedding_service
        self.chunk_repo = chunk_repo

    async def _get_resume_content(self, resume: Resume) -> str:
        """Fetch resume text, parsing the uploaded file if needed."""
        resume_content = (resume.parsed_text or "").strip()
        if resume_content:
            return resume_content

        if resume.file_path:
            try:
                from app.services.ingestion.parser import PDFParser, DOCXParser  # Lazy import

                file_path = Path(resume.file_path)
                if not file_path.exists():
                    logger.warning(f"Resume file not found: {resume.file_path}")
                else:
                    parser = None
                    if file_path.suffix.lower() == ".pdf":
                        parser = PDFParser()
                    elif file_path.suffix.lower() == ".docx":
                        parser = DOCXParser()

                    if parser:
                        parsed = await parser.parse(str(file_path))
                        resume_content = (parsed.cleaned_text or "").strip()
                        if resume_content:
                            logger.info(f"Parsed resume text length: {len(resume_content)}")
                            return resume_content
                    else:
                        logger.warning(f"Unsupported resume format: {file_path.suffix}")
            except Exception as exc:
                logger.warning(f"Failed to parse resume: {exc}")

        return resume_content or "No resume content available"
    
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
        
        resume_content = await self._get_resume_content(resume)
        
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
        
        # Call LLM with JSON expectation; fallback to raw text if invalid JSON
        try:
            result = await self.llm_client.generate_json(
                prompt=prompt,
                temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS,
                model=generation_run.model_name,
            )
        except Exception as exc:  # Guard against malformed JSON
            logger.warning(f"LLM returned non-JSON for role bullets, falling back to text parse: {exc}")
            raw_text = await self.llm_client.generate(
                prompt=prompt,
                temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS,
                model=generation_run.model_name,
            )
            bullets = [
                {"text": b}
                for b in self._split_bullets(raw_text)
            ] or [{"text": raw_text}]
            result = {
                "roles": [
                    {
                        "role_title": job_analysis.role or "Role",
                        "company": job_analysis.industry or "Company",
                        "bullets": bullets,
                    }
                ],
                "confidence": "medium",
                "hallucination_check": {"fallback": True, "error": str(exc)},
            }
        
        logger.info(f"LLM result keys: {list(result.keys())}")
        
        # Extract data
        summary_text = result.get("summary", "")
        confidence = result.get("confidence", "medium")
        
        logger.info(f"Extracted summary length: {len(summary_text)}, confidence: {confidence}")
        
        # Get resume chunks for enforcement
        resume_chunk_texts = []
        if resume_content:
            resume_chunk_texts = [resume_content]
        
        # Apply guardrails enforcement for summary (4-6 sentences limit)
        try:
            from app.services.guardrails.enforcer import GuardrailEnforcer
            enforcer = GuardrailEnforcer()
            enforcement = enforcer.enforce(
                generated_text=summary_text,
                resume_chunks=resume_chunk_texts,
                chunk_ids=source_chunks,
                section_type="summary",
            )
            summary_text = enforcement.text
            guardrails_result = {"enforcement": enforcement.__dict__}
        except Exception as exc:
            logger.warning(f"Guardrail enforcer failed for summary: {exc}")
            guardrails_result = {"enforcement_error": str(exc)}
        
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
                "guardrails": guardrails_result,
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
        resume_content = await self._get_resume_content(resume)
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
        
        # Get resume chunks for enforcement
        resume_chunk_texts = []
        if resume_content:
            resume_chunk_texts = [resume_content]
        
        # Apply guardrails enforcement for skills
        try:
            from app.services.guardrails.enforcer import GuardrailEnforcer
            enforcer = GuardrailEnforcer()
            enforcement = enforcer.enforce(
                generated_text=skills_text,
                resume_chunks=resume_chunk_texts,
                chunk_ids=source_chunks,
                section_type="skills",
            )
            skills_text = enforcement.text
            guardrails_result = {"enforcement": enforcement.__dict__}
        except Exception as exc:
            logger.warning(f"Guardrail enforcer failed for skills: {exc}")
            guardrails_result = {"enforcement_error": str(exc)}
        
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
                "guardrails": guardrails_result,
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
        resume_content = await self._get_resume_content(resume)
        source_chunks: list[str] = []
        chunk_texts: list[str] = [resume_content] if resume_content else []
        
        # Use RAG if mode is RAG-enabled
        if generation_run.mode in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            resume_ids = generation_run.metadata.get("resume_ids") if generation_run.metadata else None
            if isinstance(resume_ids, list) and len(resume_ids) > 0:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_bullets_multi(
                    resume_ids,
                    job_analysis,
                )
            else:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_bullets(
                    resume.id,
                    job_analysis,
                )
            # If retrieval returned nothing, fall back to full resume text
            if not resume_content:
                resume_content = await self._get_resume_content(resume)
            if resume_content and not chunk_texts:
                chunk_texts = [resume_content]
        
        # Load and format prompt
        prompt = self.prompt_registry.format_prompt(
            "role_bullets",
            version=generation_run.prompt_version,
            job_analysis=job_data,
            resume_content=resume_content,
        )
        
        # Call LLM; fallback to raw text if JSON is malformed
        try:
            result = await self.llm_client.generate_json(
                prompt=prompt,
                temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS,
                model=generation_run.model_name,
            )
        except Exception as exc:
            logger.warning(f"LLM returned non-JSON for role bullets, falling back to text parse: {exc}")
            raw_text = await self.llm_client.generate(
                prompt=prompt,
                temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS,
                model=generation_run.model_name,
            )
            bullets = [
                {"text": b}
                for b in self._split_bullets(raw_text)
            ] or [{"text": raw_text}]
            result = {
                "roles": [
                    {
                        "role_title": job_analysis.role or "Role",
                        "company": job_analysis.industry or "Company",
                        "bullets": bullets,
                    }
                ],
                "confidence": "medium",
                "hallucination_check": {"fallback": True, "error": str(exc)},
            }
        
        # Format bullets as text
        bullets_text = self._format_bullets_output(result.get("roles", []))
        
        # Apply guardrails to ensure bullets are grounded in resume content
        # Primary provenance/entailment validation
        guardrails_result = await self.apply_guardrails(
            generated_text=bullets_text,
            resume_chunks=chunk_texts,
            chunk_ids=source_chunks,
        )
        # Postprocess limits and warnings
        try:
            from app.services.guardrails.enforcer import GuardrailEnforcer
            enforcer = GuardrailEnforcer()
            enforcement = enforcer.enforce(
                generated_text=bullets_text,
                resume_chunks=chunk_texts,
                chunk_ids=source_chunks,
                section_type="experience",
            )
            bullets_text = enforcement.text
            guardrails_result = {"provenance": guardrails_result, "enforcement": enforcement.__dict__}
        except Exception as exc:
            logger.warning(f"Guardrail enforcer failed: {exc}")
        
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
                "guardrails": guardrails_result,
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
    ) -> tuple[str, list[str], list[str]]:
        """
        Retrieve relevant resume chunks for bullet generation.
        
        Returns:
            Tuple of (formatted_content, chunk_ids, chunk_texts)
        """
        if not self.retrieval_engine or not self.embedding_service:
            logger.warning("Retrieval engine not configured, using full resume")
            return "", [], []
        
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
        content_lines: list[str] = []
        chunk_ids: list[str] = []
        chunk_texts: list[str] = []
        
        for result in results:
            prefix = f"{result.role} at {result.company}" if result.role and result.company else ""
            if prefix:
                content_lines.append(f"{prefix}: {result.content}")
            else:
                content_lines.append(result.content)
            chunk_ids.append(result.chunk_id)
            chunk_texts.append(result.content)
        
        formatted_content = "\n".join(content_lines)
        logger.info(f"Retrieved {len(results)} experience chunks")
        
        return formatted_content, chunk_ids, chunk_texts

    async def _retrieve_content_for_bullets_multi(
        self,
        resume_ids: list[str],
        job_analysis: JobAnalysis,
    ) -> tuple[str, list[str], list[str]]:
        """
        Retrieve and combine relevant resume chunks across multiple resumes.

        Returns:
            Tuple of (formatted_content, chunk_ids, chunk_texts)
        """
        if not self.retrieval_engine or not self.embedding_service:
            logger.warning("Retrieval engine not configured, using empty multi-retrieval")
            return "", [], []

        query_text = f"{job_analysis.role} {' '.join(job_analysis.responsibilities)} {' '.join(job_analysis.must_have)}"
        query_embedding = await self.embedding_service.embed_text(query_text)

        all_lines: list[str] = []
        all_ids: list[str] = []
        all_texts: list[str] = []

        for rid in resume_ids:
            results = await self.retrieval_engine.retrieve_for_section(
                resume_id=rid,
                section_type="role_bullet",
                query_embedding=query_embedding,
                k=10,
            )
            for result in results:
                prefix = f"{result.role} at {result.company}" if result.role and result.company else ""
                if prefix:
                    all_lines.append(f"{prefix}: {result.content}")
                else:
                    all_lines.append(result.content)
                all_ids.append(result.chunk_id)
                all_texts.append(result.content)

        formatted = "\n".join(all_lines)
        logger.info(f"Multi-retrieval gathered {len(all_ids)} chunks across {len(resume_ids)} resumes")
        return formatted, all_ids, all_texts
    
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
            cat_name = category.get("category", "") or ""
            skills = category.get("skills", []) or []
            # Filter out empty skill names
            skill_names = [(s.get("name") or "").strip() for s in skills if (s.get("name") or "").strip()]
            if cat_name and skill_names:
                lines.append(f"{cat_name}: {', '.join(skill_names)}")
        
        return "\n".join(lines)
    
    def _format_bullets_output(self, roles: list) -> str:
        """Format role bullets as readable text."""
        lines = []
        for role in roles:
            role_title = (role.get("role_title") or "").strip()
            company = (role.get("company") or "").strip()
            # Handle missing company name
            if not company or company.upper() == "N/A":
                company = "(Company not specified)"
            if role_title:
                lines.append(f"\n{role_title} - {company}")
            
            bullets = role.get("bullets", []) or []
            for bullet in bullets:
                text = (bullet.get("text") or "").strip()
                if text:
                    lines.append(f"• {text}")
        
        return "\n".join(lines)

    async def generate_education(
        self,
        resume: Resume,
        job_analysis: JobAnalysis,
        generation_run: GenerationRun,
    ) -> GeneratedSection:
        """Generate education section tailored to job requirements."""
        logger.info(f"Generating education for run: {generation_run.id}")
        
        job_data = self._format_job_analysis(job_analysis)
        resume_content = await self._get_resume_content(resume)
        source_chunks = []
        chunk_texts = [resume_content] if resume_content else []
        
        if generation_run.mode in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            resume_ids = generation_run.metadata.get("resume_ids") if generation_run.metadata else None
            if isinstance(resume_ids, list) and len(resume_ids) > 0:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_education_multi(
                    resume_ids, job_analysis,
                )
            else:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_education(
                    resume.id, job_analysis,
                )
            if not resume_content:
                resume_content = await self._get_resume_content(resume)
            if resume_content and not chunk_texts:
                chunk_texts = [resume_content]
        
        prompt = self.prompt_registry.format_prompt(
            "education",
            version=generation_run.prompt_version,
            job_analysis=job_data,
            resume_content=resume_content,
        )
        
        try:
            result = await self.llm_client.generate_json(
                prompt=prompt, temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS, model=generation_run.model_name,
            )
        except Exception as exc:
            logger.warning(f"Education JSON failed, falling back to text: {exc}")
            raw_text = await self.llm_client.generate(
                prompt=prompt, temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS, model=generation_run.model_name,
            )
            result = {
                "degrees": [{"institution": "", "degree": raw_text, "field": ""}],
                "hallucination_check": {"fallback": True},
            }
        
        education_text = self._format_education_output(result.get("degrees", []))
        
        # Apply guardrails enforcement for education
        try:
            from app.services.guardrails.enforcer import GuardrailEnforcer
            enforcer = GuardrailEnforcer()
            enforcement = enforcer.enforce(
                generated_text=education_text,
                resume_chunks=chunk_texts,
                chunk_ids=source_chunks,
                section_type="education",
            )
            education_text = enforcement.text
            guardrails_result = {"enforcement": enforcement.__dict__}
        except Exception as exc:
            logger.warning(f"Guardrail enforcer failed for education: {exc}")
            guardrails_result = {"enforcement_error": str(exc)}
        
        section = GeneratedSection(
            generation_run_id=generation_run.id,
            section_type=SectionType.EDUCATION,
            content=education_text,
            confidence_score=ConfidenceScore.MEDIUM,
            source_chunks=source_chunks,
            metadata={"degrees": result.get("degrees", []), "generation_mode": generation_run.mode, "guardrails": guardrails_result},
        )
        logger.info(f"Education generated: {len(education_text)} chars")
        return section

    async def generate_projects(
        self,
        resume: Resume,
        job_analysis: JobAnalysis,
        generation_run: GenerationRun,
    ) -> GeneratedSection:
        """Generate projects section relevant to job requirements."""
        logger.info(f"Generating projects for run: {generation_run.id}")
        
        job_data = self._format_job_analysis(job_analysis)
        resume_content = await self._get_resume_content(resume)
        source_chunks = []
        chunk_texts = [resume_content] if resume_content else []
        
        if generation_run.mode in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            resume_ids = generation_run.metadata.get("resume_ids") if generation_run.metadata else None
            if isinstance(resume_ids, list) and len(resume_ids) > 0:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_projects_multi(
                    resume_ids, job_analysis,
                )
            else:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_projects(
                    resume.id, job_analysis,
                )
            if not resume_content:
                resume_content = await self._get_resume_content(resume)
            if resume_content and not chunk_texts:
                chunk_texts = [resume_content]
        
        prompt = self.prompt_registry.format_prompt(
            "projects",
            version=generation_run.prompt_version,
            job_analysis=job_data,
            resume_content=resume_content,
        )
        
        try:
            result = await self.llm_client.generate_json(
                prompt=prompt, temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS, model=generation_run.model_name,
            )
        except Exception as exc:
            logger.warning(f"Projects JSON failed, falling back to text: {exc}")
            raw_text = await self.llm_client.generate(
                prompt=prompt, temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS, model=generation_run.model_name,
            )
            result = {
                "projects": [{"title": "", "description": raw_text, "technologies": []}],
                "hallucination_check": {"fallback": True},
            }
        
        projects_text = self._format_projects_output(result.get("projects", []))
        
        # Apply guardrails enforcement for projects (max 4, 3 bullets each, no low-relevance)
        try:
            from app.services.guardrails.enforcer import GuardrailEnforcer
            enforcer = GuardrailEnforcer()
            enforcement = enforcer.enforce(
                generated_text=projects_text,
                resume_chunks=chunk_texts,
                chunk_ids=source_chunks,
                section_type="projects",
            )
            projects_text = enforcement.text
            guardrails_result = {"enforcement": enforcement.__dict__}
        except Exception as exc:
            logger.warning(f"Guardrail enforcer failed for projects: {exc}")
            guardrails_result = {"enforcement_error": str(exc)}
        
        section = GeneratedSection(
            generation_run_id=generation_run.id,
            section_type=SectionType.PROJECTS,
            content=projects_text,
            confidence_score=ConfidenceScore.MEDIUM,
            source_chunks=source_chunks,
            metadata={"projects": result.get("projects", []), "generation_mode": generation_run.mode, "guardrails": guardrails_result},
        )
        logger.info(f"Projects generated: {len(projects_text)} chars")
        return section

    async def generate_certifications(
        self,
        resume: Resume,
        job_analysis: JobAnalysis,
        generation_run: GenerationRun,
    ) -> GeneratedSection:
        """Generate certifications section (only explicit certs from resume)."""
        logger.info(f"Generating certifications for run: {generation_run.id}")
        
        job_data = self._format_job_analysis(job_analysis)
        resume_content = await self._get_resume_content(resume)
        source_chunks = []
        chunk_texts = [resume_content] if resume_content else []
        
        if generation_run.mode in [GenerationMode.RAG_4O, GenerationMode.RAG_MINI]:
            resume_ids = generation_run.metadata.get("resume_ids") if generation_run.metadata else None
            if isinstance(resume_ids, list) and len(resume_ids) > 0:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_certifications_multi(
                    resume_ids, job_analysis,
                )
            else:
                resume_content, source_chunks, chunk_texts = await self._retrieve_content_for_certifications(
                    resume.id, job_analysis,
                )
            if not resume_content:
                resume_content = await self._get_resume_content(resume)
            if resume_content and not chunk_texts:
                chunk_texts = [resume_content]
        
        prompt = self.prompt_registry.format_prompt(
            "certifications",
            version=generation_run.prompt_version,
            job_analysis=job_data,
            resume_content=resume_content,
        )
        
        try:
            result = await self.llm_client.generate_json(
                prompt=prompt, temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS, model=generation_run.model_name,
            )
        except Exception as exc:
            logger.warning(f"Certifications JSON failed, falling back to text: {exc}")
            raw_text = await self.llm_client.generate(
                prompt=prompt, temperature=settings.TEMPERATURE,
                max_tokens=settings.MAX_TOKENS, model=generation_run.model_name,
            )
            result = {
                "certifications": [{"name": "", "issued_by": "", "date": raw_text}],
                "hallucination_check": {"fallback": True},
            }
        
        certs_text = self._format_certifications_output(result.get("certifications", []))
        
        # Apply guardrails enforcement for certifications (max 5, no low-relevance)
        try:
            from app.services.guardrails.enforcer import GuardrailEnforcer
            enforcer = GuardrailEnforcer()
            enforcement = enforcer.enforce(
                generated_text=certs_text,
                resume_chunks=chunk_texts,
                chunk_ids=source_chunks,
                section_type="certifications",
            )
            certs_text = enforcement.text
            guardrails_result = {"enforcement": enforcement.__dict__}
        except Exception as exc:
            logger.warning(f"Guardrail enforcer failed for certifications: {exc}")
            guardrails_result = {"enforcement_error": str(exc)}
        
        section = GeneratedSection(
            generation_run_id=generation_run.id,
            section_type=SectionType.CERTIFICATIONS,
            content=certs_text,
            confidence_score=ConfidenceScore.MEDIUM,
            source_chunks=source_chunks,
            metadata={"certifications": result.get("certifications", []), "generation_mode": generation_run.mode, "guardrails": guardrails_result},
        )
        logger.info(f"Certifications generated: {len(certs_text)} chars")
        return section

    async def _retrieve_content_for_education(
        self, resume_id: str, job_analysis: JobAnalysis,
    ) -> tuple[str, list[str], list[str]]:
        if not self.retrieval_engine or not self.embedding_service:
            return "", [], []
        query_text = f"degree education {job_analysis.role} {job_analysis.industry}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        results = await self.retrieval_engine.retrieve_for_section(
            resume_id=resume_id, section_type="education", query_embedding=query_embedding, k=5,
        )
        content_lines, chunk_ids, chunk_texts = [], [], []
        for r in results:
            content_lines.append(r.content)
            chunk_ids.append(r.chunk_id)
            chunk_texts.append(r.content)
        return "\n".join(content_lines), chunk_ids, chunk_texts

    async def _retrieve_content_for_education_multi(
        self, resume_ids: list[str], job_analysis: JobAnalysis,
    ) -> tuple[str, list[str], list[str]]:
        if not self.retrieval_engine or not self.embedding_service:
            return "", [], []
        query_text = f"degree education {job_analysis.role}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        all_lines, all_ids, all_texts = [], [], []
        for rid in resume_ids:
            results = await self.retrieval_engine.retrieve_for_section(
                resume_id=rid, section_type="education", query_embedding=query_embedding, k=3,
            )
            for r in results:
                all_lines.append(r.content)
                all_ids.append(r.chunk_id)
                all_texts.append(r.content)
        return "\n".join(all_lines), all_ids, all_texts

    async def _retrieve_content_for_projects(
        self, resume_id: str, job_analysis: JobAnalysis,
    ) -> tuple[str, list[str], list[str]]:
        if not self.retrieval_engine or not self.embedding_service:
            return "", [], []
        query_text = f"project {' '.join(job_analysis.technologies[:3])} {job_analysis.role}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        results = await self.retrieval_engine.retrieve_for_section(
            resume_id=resume_id, section_type="project", query_embedding=query_embedding, k=5,
        )
        content_lines, chunk_ids, chunk_texts = [], [], []
        for r in results:
            content_lines.append(r.content)
            chunk_ids.append(r.chunk_id)
            chunk_texts.append(r.content)
        return "\n".join(content_lines), chunk_ids, chunk_texts

    async def _retrieve_content_for_projects_multi(
        self, resume_ids: list[str], job_analysis: JobAnalysis,
    ) -> tuple[str, list[str], list[str]]:
        if not self.retrieval_engine or not self.embedding_service:
            return "", [], []
        query_text = f"project {' '.join(job_analysis.technologies[:2])}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        all_lines, all_ids, all_texts = [], [], []
        for rid in resume_ids:
            results = await self.retrieval_engine.retrieve_for_section(
                resume_id=rid, section_type="project", query_embedding=query_embedding, k=3,
            )
            for r in results:
                all_lines.append(r.content)
                all_ids.append(r.chunk_id)
                all_texts.append(r.content)
        return "\n".join(all_lines), all_ids, all_texts

    async def _retrieve_content_for_certifications(
        self, resume_id: str, job_analysis: JobAnalysis,
    ) -> tuple[str, list[str], list[str]]:
        if not self.retrieval_engine or not self.embedding_service:
            return "", [], []
        query_text = f"certification license {job_analysis.role}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        results = await self.retrieval_engine.retrieve_for_section(
            resume_id=resume_id, section_type="certification", query_embedding=query_embedding, k=5,
        )
        content_lines, chunk_ids, chunk_texts = [], [], []
        for r in results:
            content_lines.append(r.content)
            chunk_ids.append(r.chunk_id)
            chunk_texts.append(r.content)
        return "\n".join(content_lines), chunk_ids, chunk_texts

    async def _retrieve_content_for_certifications_multi(
        self, resume_ids: list[str], job_analysis: JobAnalysis,
    ) -> tuple[str, list[str], list[str]]:
        if not self.retrieval_engine or not self.embedding_service:
            return "", [], []
        query_text = f"certification {job_analysis.role}"
        query_embedding = await self.embedding_service.embed_text(query_text)
        all_lines, all_ids, all_texts = [], [], []
        for rid in resume_ids:
            results = await self.retrieval_engine.retrieve_for_section(
                resume_id=rid, section_type="certification", query_embedding=query_embedding, k=2,
            )
            for r in results:
                all_lines.append(r.content)
                all_ids.append(r.chunk_id)
                all_texts.append(r.content)
        return "\n".join(all_lines), all_ids, all_texts

    def _format_education_output(self, degrees: list) -> str:
        """Format education degrees as readable text."""
        lines = []
        for deg in degrees:
            # Skip if degree and field are both empty
            degree = (deg.get('degree') or '').strip()
            field = (deg.get('field') or '').strip()
            inst = (deg.get('institution') or '').strip()
            
            # Skip entries with None or 'None' values
            if not degree or degree.lower() == 'none':
                continue
            if not field or field.lower() == 'none':
                continue
            
            header = f"{degree}"
            if field:
                header += f" in {field}"
            if inst and inst.lower() != 'none':
                header += f" from {inst}"
            
            year = deg.get('graduation_year')
            if year and str(year).isdigit():
                header += f" ({year})"
            
            if header.strip():
                lines.append(header.strip())
        return "\n".join(lines) if lines else ""

    def _format_projects_output(self, projects: list) -> str:
        """Format projects as readable text."""
        lines = []
        for proj in projects:
            title = (proj.get('title') or '').strip()
            if not title or title.lower() == 'none':
                continue
            
            # Start new project
            lines.append(f"\n{title}")
            
            desc = (proj.get('description') or '').strip()
            if desc and desc.lower() != 'none':
                lines.append(f"{desc}")
            
            # Add role if available
            role = (proj.get('role') or '').strip()
            if role and role.lower() != 'none':
                lines.append(f"Role: {role}")
            
            # Add timeline if available
            timeline = (proj.get('timeline') or '').strip()
            if timeline and timeline.lower() != 'none':
                lines.append(f"Timeline: {timeline}")
            
            # Add technologies
            techs = proj.get('technologies', []) or []
            if techs:
                # Filter out None/empty tech names
                valid_techs = [t.strip() for t in techs if t and isinstance(t, str) and t.strip() and t.strip().lower() != 'none']
                if valid_techs:
                    lines.append(f"Tech: {', '.join(valid_techs)}")
        
        return "\n".join(lines) if lines else ""

    def _format_certifications_output(self, certs: list) -> str:
        """Format certifications as readable text."""
        lines = []
        for cert in certs:
            name = (cert.get('name') or '').strip()
            if not name or name.lower() == 'none':
                continue
            
            entry = name
            
            # Add issuer if available
            issued = (cert.get('issuer') or '').strip() or (cert.get('issued_by') or '').strip()
            if issued and issued.lower() != 'none':
                entry += f" ({issued})"
            
            # Add issue date if available
            date_str = (cert.get('issue_date') or '').strip() or (cert.get('date') or '').strip()
            if date_str and date_str.lower() != 'none':
                entry += f" - {date_str}"
            
            # Add expiration if available
            exp_date = (cert.get('expiration_date') or '').strip()
            if exp_date and exp_date.lower() != 'none':
                entry += f" (expires {exp_date})"
            
            if entry.strip():
                lines.append(entry.strip())
        
        return "\n".join(lines) if lines else ""
    
    def _apply_enforcer(self, text: str, chunk_texts: list, source_chunks: list, section_type: str) -> tuple:
        """Apply guardrails enforcer and return (enforced_text, guardrails_result)."""
        from app.services.guardrails.enforcer import GuardrailEnforcer
        
        try:
            enforcer = GuardrailEnforcer()
            enforcement = enforcer.enforce(
                generated_text=text,
                resume_chunks=chunk_texts,
                chunk_ids=source_chunks,
                section_type=section_type,
            )
            return enforcement.text, {"enforcement": enforcement.__dict__}
        except Exception as exc:
            logger.warning(f"Guardrail enforcer failed for {section_type}: {exc}")
            return text, {"enforcement_error": str(exc)}
