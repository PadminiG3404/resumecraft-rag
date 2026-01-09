"""
Job description analysis service using LLM.
"""
from typing import Any
import re

from app.core.logging import get_logger
from app.domain.job import JobDescription, JobAnalysis, JobAnalysisStatus
from app.infra.llm.openai_client import OpenAIClient

logger = get_logger(__name__)


class JobAnalyzer:
    """
    Service for analyzing job descriptions using LLM.
    """
    
    SYSTEM_PROMPT = """You are an expert job description analyzer for technical roles.
Extract structured information from job descriptions with high accuracy.
You MUST respond with valid JSON only. Do not invent or assume information that is not present in the job description.
If a field is not mentioned, use null or an empty array as appropriate."""
    
    ANALYSIS_PROMPT_TEMPLATE = """Analyze the following job description and extract structured information.

Job Description:
{job_description}

Extract and return the following information in JSON format:
{{
  "role": "exact job title",
  "seniority_level": "junior/mid/senior/lead/principal or null",
  "hard_skills": ["skill1", "skill2"],
  "soft_skills": ["skill1", "skill2"],
  "tools": ["tool1", "tool2"],
  "technologies": ["tech1", "tech2"],
  "must_have": ["requirement1", "requirement2"],
  "nice_to_have": ["optional1", "optional2"],
  "years_of_experience": number or null,
  "education_requirements": ["degree1", "degree2"],
  "certifications": ["cert1", "cert2"],
  "responsibilities": ["resp1", "resp2"],
  "industry": "industry name or null",
  "company": "company name if mentioned or null"
}}

Important guidelines:
- Only extract information explicitly stated in the job description
- Do not infer or assume missing information
- Use null for missing single values
- Use empty arrays [] for missing list values
- Be precise with technical terms and requirements
- Distinguish between must-have and nice-to-have requirements

Respond with valid JSON only."""
    
    def __init__(self):
        self.llm_client = OpenAIClient()

    @staticmethod
    def _normalize_years_of_experience(value: Any) -> int | None:
        """Best-effort coercion of LLM output to an int years value.

        The LLM sometimes returns ranges or text (e.g., "2-6 years").
        We pick the first integer we see to satisfy the schema; if none
        are present, we return None.
        """
        if value is None:
            return None

        if isinstance(value, (int, float)):
            return int(value)

        if isinstance(value, str):
            numbers = re.findall(r"\d+", value)
            if numbers:
                return int(numbers[0])

        return None
    
    async def analyze(self, job_description: JobDescription) -> JobAnalysis:
        """
        Analyze job description and extract structured information.
        
        Args:
            job_description: Job description entity
            
        Returns:
            JobAnalysis: Extracted job analysis
        """
        logger.info(f"Analyzing job description: {job_description.id}")
        
        # Build prompt
        prompt = self.ANALYSIS_PROMPT_TEMPLATE.format(
            job_description=job_description.raw_text
        )
        
        # Call LLM
        result = await self.llm_client.generate_json(
            prompt=prompt,
            system_prompt=self.SYSTEM_PROMPT,
            temperature=0.1,  # Low temperature for deterministic extraction
            max_tokens=2000,
        )
        
        # Create JobAnalysis entity
        analysis = JobAnalysis(
            job_description_id=job_description.id,
            role=result.get("role", "Unknown"),
            seniority_level=result.get("seniority_level"),
            hard_skills=result.get("hard_skills", []),
            soft_skills=result.get("soft_skills", []),
            tools=result.get("tools", []),
            technologies=result.get("technologies", []),
            must_have=result.get("must_have", []),
            nice_to_have=result.get("nice_to_have", []),
            years_of_experience=self._normalize_years_of_experience(
                result.get("years_of_experience")
            ),
            education_requirements=result.get("education_requirements", []),
            certifications=result.get("certifications", []),
            responsibilities=result.get("responsibilities", []),
            industry=result.get("industry"),
            metadata={"raw_llm_response": result},
        )
        
        logger.info(f"Job analysis completed for role: {analysis.role}")
        return analysis
