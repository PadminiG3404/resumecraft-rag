"""
Provenance assembly service.
Creates final grounded output with evidence, confidence, and warnings.
"""
from dataclasses import dataclass, field
from typing import Optional

from app.core.logging import get_logger
from app.services.guardrails.claim_extractor import ClaimExtractor, Claim, ClaimType
from app.services.guardrails.evidence_validator import (
    EvidenceValidator,
    ClaimValidation,
    ConfidenceLevel,
)

logger = get_logger(__name__)


@dataclass
class EvidenceReference:
    """Reference to a piece of evidence."""
    chunk_id: str
    content_snippet: str  # First 100 chars of chunk
    match_score: float


@dataclass
class GroundedBullet:
    """
    Final grounded bullet point with full provenance.
    """
    text: str
    evidence: list[EvidenceReference] = field(default_factory=list)
    confidence: str = "MEDIUM"  # HIGH, MEDIUM, LOW, UNVERIFIED
    warnings: list[str] = field(default_factory=list)
    claim_validation: dict = field(default_factory=dict)  # Detailed claim analysis
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "text": self.text,
            "evidence": [
                {
                    "chunk_id": e.chunk_id,
                    "content_snippet": e.content_snippet,
                    "match_score": e.match_score,
                }
                for e in self.evidence
            ],
            "confidence": self.confidence,
            "warnings": self.warnings,
            "claim_analysis": {
                "total_claims": self.claim_validation.get("total_claims", 0),
                "grounded_claims": self.claim_validation.get("grounded_claims", 0),
                "grounding_rate": self.claim_validation.get("grounding_rate", 0),
            },
        }


class ProvenanceAssembler:
    """
    Assembles final grounded output with complete provenance tracking.
    Combines claim extraction, evidence validation, and formatting.
    """
    
    def __init__(self, llm_client=None, use_entailment: bool = False):
        self.claim_extractor = ClaimExtractor()
        self.evidence_validator = EvidenceValidator(
            use_entailment=use_entailment,
            llm_client=llm_client,
        )
        self.llm_client = llm_client
    
    async def assemble_bullet(
        self,
        text: str,
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> GroundedBullet:
        """
        Assemble grounded bullet with full provenance.
        
        Args:
            text: Generated bullet text
            resume_chunks: Retrieved resume chunks for validation
            chunk_ids: IDs of resume chunks
            
        Returns:
            GroundedBullet: Grounded bullet with evidence and confidence
        """
        logger.info(f"Assembling provenance for bullet: {text[:50]}...")
        
        # Extract claims from text
        claims = self.claim_extractor.extract_claims(text)
        claims = self.claim_extractor.deduplicate_claims(claims)
        logger.info(f"Extracted {len(claims)} claims")
        
        # Validate claims against resume
        validations = await self.evidence_validator.validate_claims(
            claims,
            resume_chunks,
            chunk_ids,
        )
        
        # Collect evidence
        evidence_refs = self._collect_evidence(validations)
        
        # Determine overall confidence
        confidence = self._determine_overall_confidence(validations)
        
        # Collect warnings
        warnings = self._collect_warnings(validations)
        
        # Get validation summary
        summary = self.evidence_validator.get_validation_summary(validations)
        
        # Create grounded bullet
        grounded = GroundedBullet(
            text=text,
            evidence=evidence_refs,
            confidence=confidence,
            warnings=warnings,
            claim_validation=summary,
        )
        
        logger.info(f"Bullet confidence: {confidence}, evidence: {len(evidence_refs)}, warnings: {len(warnings)}")
        return grounded
    
    async def assemble_section(
        self,
        section_text: str,
        bullets: list[str],
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> dict:
        """
        Assemble grounded section with multiple bullets.
        
        Args:
            section_text: Full section text
            bullets: Individual bullet points
            resume_chunks: Retrieved resume chunks
            chunk_ids: Chunk IDs
            
        Returns:
            dict: Grounded section with all bullets
        """
        grounded_bullets = []
        
        for bullet in bullets:
            if bullet.strip():
                grounded = await self.assemble_bullet(bullet, resume_chunks, chunk_ids)
                grounded_bullets.append(grounded)
        
        # Summary statistics
        avg_confidence = self._calculate_avg_confidence(grounded_bullets)
        total_warnings = sum(len(b.warnings) for b in grounded_bullets)
        total_evidence = sum(len(b.evidence) for b in grounded_bullets)
        
        return {
            "section_text": section_text,
            "bullets": [b.to_dict() for b in grounded_bullets],
            "summary": {
                "total_bullets": len(grounded_bullets),
                "avg_confidence": avg_confidence,
                "total_evidence_references": total_evidence,
                "total_warnings": total_warnings,
            },
        }
    
    def _collect_evidence(self, validations: list[ClaimValidation]) -> list[EvidenceReference]:
        """
        Collect unique evidence references from validations.
        
        Args:
            validations: Claim validations
            
        Returns:
            list[EvidenceReference]: Unique evidence references
        """
        evidence_dict = {}
        
        for validation in validations:
            for matched_evidence in validation.matched_evidence:
                chunk_id = matched_evidence.chunk_id
                
                if chunk_id not in evidence_dict:
                    snippet = matched_evidence.chunk_content[:100]
                    if len(matched_evidence.chunk_content) > 100:
                        snippet += "..."
                    
                    evidence_dict[chunk_id] = EvidenceReference(
                        chunk_id=chunk_id,
                        content_snippet=snippet,
                        match_score=matched_evidence.match_score,
                    )
                else:
                    # Update score if this is a better match
                    evidence_dict[chunk_id].match_score = max(
                        evidence_dict[chunk_id].match_score,
                        matched_evidence.match_score,
                    )
        
        # Sort by match score
        return sorted(
            evidence_dict.values(),
            key=lambda e: e.match_score,
            reverse=True,
        )
    
    def _determine_overall_confidence(self, validations: list[ClaimValidation]) -> str:
        """
        Determine overall confidence level for bullet.
        
        Args:
            validations: Claim validations
            
        Returns:
            str: Confidence level (HIGH, MEDIUM, LOW, UNVERIFIED)
        """
        if not validations:
            return "UNVERIFIED"
        
        # Count by confidence level
        high_count = sum(1 for v in validations if v.confidence == ConfidenceLevel.HIGH)
        medium_count = sum(1 for v in validations if v.confidence == ConfidenceLevel.MEDIUM)
        low_count = sum(1 for v in validations if v.confidence == ConfidenceLevel.LOW)
        not_found = sum(1 for v in validations if v.confidence == ConfidenceLevel.NOT_FOUND)
        
        total = len(validations)
        
        # Decision logic
        if not_found == total:
            return "UNVERIFIED"  # No claims or all ungrounded
        
        if not_found > 0:
            return "LOW"  # Some ungrounded claims
        
        if high_count >= total * 0.7:
            return "HIGH"  # Most claims high confidence
        
        if high_count + medium_count >= total * 0.7:
            return "MEDIUM"  # Most claims medium+ confidence
        
        return "LOW"  # Many low confidence claims
    
    def _collect_warnings(self, validations: list[ClaimValidation]) -> list[str]:
        """
        Collect all warnings from validations.
        
        Args:
            validations: Claim validations
            
        Returns:
            list[str]: Unique warnings
        """
        warnings_set = set()
        
        for validation in validations:
            for warning in validation.warnings:
                warnings_set.add(warning)
        
        return sorted(list(warnings_set))
    
    def _calculate_avg_confidence(self, bullets: list[GroundedBullet]) -> str:
        """
        Calculate average confidence across bullets.
        
        Args:
            bullets: List of grounded bullets
            
        Returns:
            str: Average confidence level
        """
        if not bullets:
            return "UNVERIFIED"
        
        # Score confidences
        scores = {
            "HIGH": 3,
            "MEDIUM": 2,
            "LOW": 1,
            "UNVERIFIED": 0,
        }
        
        avg_score = sum(scores.get(b.confidence, 0) for b in bullets) / len(bullets)
        
        if avg_score >= 2.5:
            return "HIGH"
        elif avg_score >= 1.5:
            return "MEDIUM"
        elif avg_score >= 0.5:
            return "LOW"
        else:
            return "UNVERIFIED"


class ProvenanceFormatter:
    """
    Formats provenance for display and storage.
    """
    
    @staticmethod
    def format_for_display(grounded_bullet: GroundedBullet) -> str:
        """
        Format grounded bullet for display.
        
        Args:
            grounded_bullet: Grounded bullet
            
        Returns:
            str: Formatted text with confidence indicator
        """
        confidence_icon = {
            "HIGH": "✓",
            "MEDIUM": "⊙",
            "LOW": "⊗",
            "UNVERIFIED": "?",
        }
        
        icon = confidence_icon.get(grounded_bullet.confidence, "?")
        
        output = f"{icon} {grounded_bullet.text}\n"
        
        if grounded_bullet.warnings:
            output += "  ⚠️ Warnings:\n"
            for warning in grounded_bullet.warnings:
                output += f"    - {warning}\n"
        
        if grounded_bullet.evidence:
            output += f"  📎 Evidence: {len(grounded_bullet.evidence)} chunk(s)\n"
        
        return output
    
    @staticmethod
    def format_for_storage(grounded_bullet: GroundedBullet) -> dict:
        """
        Format grounded bullet for database storage.
        
        Args:
            grounded_bullet: Grounded bullet
            
        Returns:
            dict: Storage format
        """
        return {
            "text": grounded_bullet.text,
            "confidence": grounded_bullet.confidence,
            "evidence_count": len(grounded_bullet.evidence),
            "evidence_chunk_ids": [e.chunk_id for e in grounded_bullet.evidence],
            "warnings": grounded_bullet.warnings,
            "validation_summary": grounded_bullet.claim_validation,
        }
