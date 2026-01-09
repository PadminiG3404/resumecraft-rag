"""
Auto-metrics engine for evaluating generated resume content.
Implements JD keyword coverage, skill overlap, and duplicate detection.
"""
from dataclasses import dataclass, field
from typing import Optional
import re
from collections import Counter

from app.core.logging import get_logger
from app.domain.job import JobAnalysis
from app.domain.generation import GeneratedSection

logger = get_logger(__name__)


@dataclass
class KeywordCoverage:
    """Keyword coverage metrics."""
    total_keywords: int
    matched_keywords: int
    coverage_percentage: float
    missing_keywords: list[str] = field(default_factory=list)
    matched_keywords_list: list[str] = field(default_factory=list)


@dataclass
class SkillOverlap:
    """Skill overlap metrics."""
    total_required_skills: int
    matched_skills: int
    overlap_percentage: float
    missing_skills: list[str] = field(default_factory=list)
    matched_skills_list: list[str] = field(default_factory=list)
    extra_skills: list[str] = field(default_factory=list)


@dataclass
class DuplicateDetection:
    """Duplicate detection results."""
    total_bullets: int
    duplicate_count: int
    duplicate_groups: list[list[int]] = field(default_factory=list)
    similarity_threshold: float = 0.85


@dataclass
class GenerationMetrics:
    """
    Comprehensive metrics for a generation run.
    """
    generation_run_id: str
    keyword_coverage: KeywordCoverage
    skill_overlap: SkillOverlap
    duplicate_detection: DuplicateDetection
    content_length: int
    section_count: int
    avg_confidence: float
    warning_count: int
    grounding_rate: Optional[float] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "generation_run_id": self.generation_run_id,
            "keyword_coverage": {
                "total": self.keyword_coverage.total_keywords,
                "matched": self.keyword_coverage.matched_keywords,
                "percentage": self.keyword_coverage.coverage_percentage,
                "missing": self.keyword_coverage.missing_keywords,
            },
            "skill_overlap": {
                "total_required": self.skill_overlap.total_required_skills,
                "matched": self.skill_overlap.matched_skills,
                "percentage": self.skill_overlap.overlap_percentage,
                "missing": self.skill_overlap.missing_skills,
            },
            "duplicate_detection": {
                "total_bullets": self.duplicate_detection.total_bullets,
                "duplicates": self.duplicate_detection.duplicate_count,
                "duplicate_groups": self.duplicate_detection.duplicate_groups,
            },
            "content_quality": {
                "total_length": self.content_length,
                "section_count": self.section_count,
                "avg_confidence": self.avg_confidence,
                "warning_count": self.warning_count,
                "grounding_rate": self.grounding_rate,
            },
        }


class AutoMetricsEngine:
    """
    Automatically calculates metrics for generated resume content.
    """
    
    def __init__(self):
        self.duplicate_threshold = 0.85
    
    async def calculate_metrics(
        self,
        generation_run_id: str,
        sections: list[GeneratedSection],
        job_analysis: JobAnalysis,
    ) -> GenerationMetrics:
        """
        Calculate comprehensive metrics for a generation run.
        
        Args:
            generation_run_id: Generation run ID
            sections: Generated sections
            job_analysis: Job analysis for comparison
            
        Returns:
            GenerationMetrics: Calculated metrics
        """
        logger.info(f"Calculating metrics for generation run: {generation_run_id}")
        
        # Combine all section content
        full_text = "\n".join(s.content for s in sections)
        
        # Calculate keyword coverage
        keyword_coverage = self._calculate_keyword_coverage(full_text, job_analysis)
        
        # Calculate skill overlap
        skill_overlap = self._calculate_skill_overlap(full_text, job_analysis)
        
        # Extract bullets for duplicate detection
        bullets = self._extract_bullets(full_text)
        duplicate_detection = self._detect_duplicates(bullets)
        
        # Calculate content quality metrics
        content_length = len(full_text)
        section_count = len(sections)
        avg_confidence = self._calculate_avg_confidence(sections)
        warning_count = sum(len(s.metadata.get("warnings", [])) for s in sections)
        
        # Calculate grounding rate if available
        grounding_rate = self._calculate_grounding_rate(sections)
        
        metrics = GenerationMetrics(
            generation_run_id=generation_run_id,
            keyword_coverage=keyword_coverage,
            skill_overlap=skill_overlap,
            duplicate_detection=duplicate_detection,
            content_length=content_length,
            section_count=section_count,
            avg_confidence=avg_confidence,
            warning_count=warning_count,
            grounding_rate=grounding_rate,
        )
        
        logger.info(f"Metrics calculated: {keyword_coverage.coverage_percentage:.1f}% keyword coverage, "
                   f"{skill_overlap.overlap_percentage:.1f}% skill overlap")
        
        return metrics
    
    def _calculate_keyword_coverage(
        self,
        content: str,
        job_analysis: JobAnalysis,
    ) -> KeywordCoverage:
        """
        Calculate JD keyword coverage.
        
        Args:
            content: Generated content
            job_analysis: Job analysis with keywords
            
        Returns:
            KeywordCoverage: Coverage metrics
        """
        # Extract keywords from job analysis
        keywords = set()
        
        # Add must-have keywords
        keywords.update(k.lower() for k in job_analysis.must_have)
        
        # Add responsibilities
        for resp in job_analysis.responsibilities:
            # Extract key phrases (2-3 word combinations)
            words = resp.lower().split()
            keywords.update(words)
        
        # Add role keywords
        if job_analysis.role:
            keywords.add(job_analysis.role.lower())
        
        # Remove common words
        stop_words = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "by"}
        keywords = {k for k in keywords if k not in stop_words and len(k) > 2}
        
        content_lower = content.lower()
        
        # Check which keywords are present
        matched = []
        missing = []
        
        for keyword in keywords:
            if keyword in content_lower:
                matched.append(keyword)
            else:
                missing.append(keyword)
        
        total = len(keywords)
        matched_count = len(matched)
        coverage = (matched_count / total * 100) if total > 0 else 0
        
        return KeywordCoverage(
            total_keywords=total,
            matched_keywords=matched_count,
            coverage_percentage=round(coverage, 2),
            missing_keywords=missing[:10],  # Top 10 missing
            matched_keywords_list=matched,
        )
    
    def _calculate_skill_overlap(
        self,
        content: str,
        job_analysis: JobAnalysis,
    ) -> SkillOverlap:
        """
        Calculate skill overlap between generated content and job requirements.
        
        Args:
            content: Generated content
            job_analysis: Job analysis with required skills
            
        Returns:
            SkillOverlap: Overlap metrics
        """
        # Collect all required skills
        required_skills = set()
        required_skills.update(s.lower() for s in job_analysis.hard_skills)
        required_skills.update(s.lower() for s in job_analysis.soft_skills)
        required_skills.update(s.lower() for s in job_analysis.tools)
        required_skills.update(s.lower() for s in job_analysis.technologies)
        
        content_lower = content.lower()
        
        # Find matched and missing skills
        matched = []
        missing = []
        
        for skill in required_skills:
            if skill in content_lower:
                matched.append(skill)
            else:
                missing.append(skill)
        
        # Find extra skills (mentioned but not required)
        # This is a simplified version - could be enhanced
        extra = []
        
        total = len(required_skills)
        matched_count = len(matched)
        overlap = (matched_count / total * 100) if total > 0 else 0
        
        return SkillOverlap(
            total_required_skills=total,
            matched_skills=matched_count,
            overlap_percentage=round(overlap, 2),
            missing_skills=missing[:10],  # Top 10 missing
            matched_skills_list=matched,
            extra_skills=extra,
        )
    
    def _detect_duplicates(self, bullets: list[str]) -> DuplicateDetection:
        """
        Detect duplicate or highly similar bullets.
        
        Args:
            bullets: List of bullet points
            
        Returns:
            DuplicateDetection: Duplicate detection results
        """
        duplicate_groups = []
        seen_indices = set()
        
        for i, bullet1 in enumerate(bullets):
            if i in seen_indices:
                continue
            
            group = [i]
            
            for j, bullet2 in enumerate(bullets[i+1:], start=i+1):
                if j in seen_indices:
                    continue
                
                similarity = self._calculate_similarity(bullet1, bullet2)
                
                if similarity >= self.duplicate_threshold:
                    group.append(j)
                    seen_indices.add(j)
            
            if len(group) > 1:
                duplicate_groups.append(group)
                seen_indices.add(i)
        
        duplicate_count = sum(len(group) - 1 for group in duplicate_groups)
        
        return DuplicateDetection(
            total_bullets=len(bullets),
            duplicate_count=duplicate_count,
            duplicate_groups=duplicate_groups,
            similarity_threshold=self.duplicate_threshold,
        )
    
    def _extract_bullets(self, text: str) -> list[str]:
        """
        Extract bullet points from text.
        
        Args:
            text: Text containing bullets
            
        Returns:
            list[str]: Individual bullets
        """
        bullets = []
        lines = text.split("\n")
        
        for line in lines:
            line = line.strip()
            if line:
                # Remove bullet prefix
                line = line.lstrip("•-*→ ")
                if line and len(line) > 10:  # Minimum length
                    bullets.append(line.lower())
        
        return bullets
    
    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """
        Calculate similarity between two texts using Jaccard similarity.
        
        Args:
            text1: First text
            text2: Second text
            
        Returns:
            float: Similarity score (0.0-1.0)
        """
        # Tokenize
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        # Jaccard similarity
        intersection = len(words1 & words2)
        union = len(words1 | words2)
        
        return intersection / union if union > 0 else 0.0
    
    def _calculate_avg_confidence(self, sections: list[GeneratedSection]) -> float:
        """
        Calculate average confidence across sections.
        
        Args:
            sections: Generated sections
            
        Returns:
            float: Average confidence (0.0-1.0)
        """
        if not sections:
            return 0.0
        
        confidence_map = {
            "HIGH": 1.0,
            "MEDIUM": 0.66,
            "LOW": 0.33,
        }
        
        total = 0.0
        for section in sections:
            confidence_str = section.confidence_score.value.upper()
            total += confidence_map.get(confidence_str, 0.5)
        
        return round(total / len(sections), 2)
    
    def _calculate_grounding_rate(self, sections: list[GeneratedSection]) -> Optional[float]:
        """
        Calculate average grounding rate from section metadata.
        
        Args:
            sections: Generated sections
            
        Returns:
            float: Average grounding rate or None
        """
        rates = []
        
        for section in sections:
            claim_analysis = section.metadata.get("claim_analysis", {})
            if "grounding_rate" in claim_analysis:
                rates.append(claim_analysis["grounding_rate"])
        
        if not rates:
            return None
        
        return round(sum(rates) / len(rates), 2)


class MetricsComparator:
    """
    Compare metrics between different generation runs.
    """
    
    def compare_metrics(
        self,
        metrics1: GenerationMetrics,
        metrics2: GenerationMetrics,
    ) -> dict:
        """
        Compare two sets of metrics.
        
        Args:
            metrics1: First metrics (e.g., prompt-only)
            metrics2: Second metrics (e.g., RAG)
            
        Returns:
            dict: Comparison results with deltas
        """
        comparison = {
            "run1_id": metrics1.generation_run_id,
            "run2_id": metrics2.generation_run_id,
            "keyword_coverage": {
                "run1": metrics1.keyword_coverage.coverage_percentage,
                "run2": metrics2.keyword_coverage.coverage_percentage,
                "delta": round(metrics2.keyword_coverage.coverage_percentage - metrics1.keyword_coverage.coverage_percentage, 2),
            },
            "skill_overlap": {
                "run1": metrics1.skill_overlap.overlap_percentage,
                "run2": metrics2.skill_overlap.overlap_percentage,
                "delta": round(metrics2.skill_overlap.overlap_percentage - metrics1.skill_overlap.overlap_percentage, 2),
            },
            "duplicates": {
                "run1": metrics1.duplicate_detection.duplicate_count,
                "run2": metrics2.duplicate_detection.duplicate_count,
                "delta": metrics2.duplicate_detection.duplicate_count - metrics1.duplicate_detection.duplicate_count,
            },
            "confidence": {
                "run1": metrics1.avg_confidence,
                "run2": metrics2.avg_confidence,
                "delta": round(metrics2.avg_confidence - metrics1.avg_confidence, 2),
            },
            "warnings": {
                "run1": metrics1.warning_count,
                "run2": metrics2.warning_count,
                "delta": metrics2.warning_count - metrics1.warning_count,
            },
        }
        
        if metrics1.grounding_rate is not None and metrics2.grounding_rate is not None:
            comparison["grounding_rate"] = {
                "run1": metrics1.grounding_rate,
                "run2": metrics2.grounding_rate,
                "delta": round(metrics2.grounding_rate - metrics1.grounding_rate, 2),
            }
        
        # Determine winner
        comparison["winner"] = self._determine_winner(comparison)
        
        return comparison
    
    def _determine_winner(self, comparison: dict) -> str:
        """
        Determine which run performed better.
        
        Args:
            comparison: Comparison results
            
        Returns:
            str: "run1", "run2", or "tie"
        """
        score1 = 0
        score2 = 0
        
        # Higher keyword coverage is better
        if comparison["keyword_coverage"]["delta"] > 5:
            score2 += 1
        elif comparison["keyword_coverage"]["delta"] < -5:
            score1 += 1
        
        # Higher skill overlap is better
        if comparison["skill_overlap"]["delta"] > 5:
            score2 += 1
        elif comparison["skill_overlap"]["delta"] < -5:
            score1 += 1
        
        # Fewer duplicates is better
        if comparison["duplicates"]["delta"] < -1:
            score2 += 1
        elif comparison["duplicates"]["delta"] > 1:
            score1 += 1
        
        # Higher confidence is better
        if comparison["confidence"]["delta"] > 0.1:
            score2 += 1
        elif comparison["confidence"]["delta"] < -0.1:
            score1 += 1
        
        # Fewer warnings is better
        if comparison["warnings"]["delta"] < -1:
            score2 += 1
        elif comparison["warnings"]["delta"] > 1:
            score1 += 1
        
        if score2 > score1:
            return "run2"
        elif score1 > score2:
            return "run1"
        else:
            return "tie"
