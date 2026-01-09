"""
Evidence matching and validation service.
Matches claims against retrieved chunks to verify groundedness.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from difflib import SequenceMatcher
import re

from app.core.logging import get_logger
from app.services.guardrails.claim_extractor import Claim, ClaimType

logger = get_logger(__name__)


class MatchingStrategy(str, Enum):
    """Evidence matching strategies."""
    EXACT = "exact"
    FUZZY = "fuzzy"
    ENTAILMENT = "entailment"


class ConfidenceLevel(str, Enum):
    """Confidence in evidence match."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NOT_FOUND = "not_found"


@dataclass
class MatchedEvidence:
    """
    Evidence matching a claim.
    """
    chunk_id: str
    chunk_content: str
    match_text: str
    match_score: float  # 0.0-1.0
    strategy: MatchingStrategy
    location: int = 0


@dataclass
class ClaimValidation:
    """
    Validation result for a single claim.
    """
    claim: Claim
    matched_evidence: list[MatchedEvidence] = field(default_factory=list)
    confidence: ConfidenceLevel = ConfidenceLevel.NOT_FOUND
    warnings: list[str] = field(default_factory=list)
    
    @property
    def is_grounded(self) -> bool:
        """Check if claim has supporting evidence."""
        return self.confidence != ConfidenceLevel.NOT_FOUND


class EvidenceValidator:
    """
    Validates claims against retrieved resume chunks.
    Performs exact matching, fuzzy matching, and optional LLM entailment.
    """
    
    def __init__(self, use_entailment: bool = False, llm_client=None):
        self.use_entailment = use_entailment
        self.llm_client = llm_client
    
    async def validate_claim(
        self,
        claim: Claim,
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> ClaimValidation:
        """
        Validate a single claim against resume chunks.
        
        Args:
            claim: Claim to validate
            resume_chunks: List of resume chunk texts
            chunk_ids: List of corresponding chunk IDs
            
        Returns:
            ClaimValidation: Validation result with evidence
        """
        validation = ClaimValidation(claim=claim)
        
        # Try exact match first
        exact_matches = self._exact_match(claim, resume_chunks, chunk_ids)
        validation.matched_evidence.extend(exact_matches)
        
        # Try fuzzy match if no exact match
        if not exact_matches:
            fuzzy_matches = self._fuzzy_match(claim, resume_chunks, chunk_ids)
            validation.matched_evidence.extend(fuzzy_matches)
        
        # Try LLM entailment if enabled and no previous matches
        if not validation.matched_evidence and self.use_entailment:
            entailment_matches = await self._entailment_match(
                claim,
                resume_chunks,
                chunk_ids,
            )
            validation.matched_evidence.extend(entailment_matches)
        
        # Determine confidence based on evidence
        validation.confidence = self._determine_confidence(validation, claim)
        
        # Add warnings if needed
        validation.warnings = self._generate_warnings(validation, claim)
        
        logger.info(f"Validated claim '{claim.text}': {validation.confidence}")
        return validation
    
    async def validate_claims(
        self,
        claims: list[Claim],
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> list[ClaimValidation]:
        """
        Validate multiple claims.
        
        Args:
            claims: Claims to validate
            resume_chunks: Resume chunk texts
            chunk_ids: Chunk IDs
            
        Returns:
            list[ClaimValidation]: Validation results
        """
        validations = []
        
        for claim in claims:
            validation = await self.validate_claim(claim, resume_chunks, chunk_ids)
            validations.append(validation)
        
        return validations
    
    def _exact_match(
        self,
        claim: Claim,
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> list[MatchedEvidence]:
        """
        Find exact matches for claim in chunks.
        
        Args:
            claim: Claim to match
            resume_chunks: Chunk texts
            chunk_ids: Chunk IDs
            
        Returns:
            list[MatchedEvidence]: Matched evidence
        """
        matches = []
        claim_text = claim.text.lower()
        
        for chunk, chunk_id in zip(resume_chunks, chunk_ids):
            chunk_lower = chunk.lower()
            
            # Check if claim text appears in chunk
            if claim_text in chunk_lower:
                matches.append(MatchedEvidence(
                    chunk_id=chunk_id,
                    chunk_content=chunk,
                    match_text=claim.text,
                    match_score=1.0,
                    strategy=MatchingStrategy.EXACT,
                    location=chunk_lower.find(claim_text),
                ))
            
            # For numbers, look for variations
            elif claim.claim_type == ClaimType.NUMBER:
                number_match = self._find_number_in_chunk(claim.text, chunk)
                if number_match:
                    matches.append(MatchedEvidence(
                        chunk_id=chunk_id,
                        chunk_content=chunk,
                        match_text=number_match,
                        match_score=0.95,
                        strategy=MatchingStrategy.EXACT,
                        location=chunk.find(number_match),
                    ))
        
        return matches
    
    def _fuzzy_match(
        self,
        claim: Claim,
        resume_chunks: list[str],
        chunk_ids: list[str],
        threshold: float = 0.75,
    ) -> list[MatchedEvidence]:
        """
        Find fuzzy matches for claim in chunks.
        
        Args:
            claim: Claim to match
            resume_chunks: Chunk texts
            chunk_ids: Chunk IDs
            threshold: Minimum similarity (0.0-1.0)
            
        Returns:
            list[MatchedEvidence]: Matched evidence
        """
        matches = []
        claim_text = claim.text.lower()
        
        for chunk, chunk_id in zip(resume_chunks, chunk_ids):
            chunk_lower = chunk.lower()
            
            # Split chunk into sentences
            sentences = re.split(r'[.!?]', chunk_lower)
            
            for sentence in sentences:
                similarity = SequenceMatcher(None, claim_text, sentence.strip()).ratio()
                
                if threshold <= similarity < 1.0:  # Don't repeat exact matches
                    matches.append(MatchedEvidence(
                        chunk_id=chunk_id,
                        chunk_content=chunk,
                        match_text=sentence.strip(),
                        match_score=similarity,
                        strategy=MatchingStrategy.FUZZY,
                        location=chunk.lower().find(sentence.strip()),
                    ))
        
        # Return top matches
        return sorted(matches, key=lambda m: m.match_score, reverse=True)[:3]
    
    async def _entailment_match(
        self,
        claim: Claim,
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> list[MatchedEvidence]:
        """
        Find entailment matches using LLM.
        
        Args:
            claim: Claim to match
            resume_chunks: Chunk texts
            chunk_ids: Chunk IDs
            
        Returns:
            list[MatchedEvidence]: Matched evidence
        """
        if not self.llm_client:
            return []
        
        matches = []
        
        for chunk, chunk_id in zip(resume_chunks, chunk_ids):
            try:
                # Use LLM to check if chunk entails claim
                prompt = f"""Does the following resume content support the claim?

Claim: {claim.text}

Resume content: {chunk}

Respond with only JSON: {{"entails": true/false, "reasoning": "brief explanation"}}"""
                
                result = await self.llm_client.generate_json(
                    prompt=prompt,
                    temperature=0.3,
                    max_tokens=100,
                )
                
                if result.get("entails"):
                    matches.append(MatchedEvidence(
                        chunk_id=chunk_id,
                        chunk_content=chunk,
                        match_text=chunk[:100] + "..." if len(chunk) > 100 else chunk,
                        match_score=0.7,  # Lower score for LLM inference
                        strategy=MatchingStrategy.ENTAILMENT,
                    ))
            
            except Exception as e:
                logger.warning(f"Entailment match error: {e}")
        
        return matches
    
    def _find_number_in_chunk(self, claim_text: str, chunk: str) -> Optional[str]:
        """
        Extract number from claim and find it or similar in chunk.
        
        Args:
            claim_text: Claim text containing a number
            chunk: Chunk to search
            
        Returns:
            str: Found number or None
        """
        # Extract number from claim
        numbers = re.findall(r'\d+(?:\.\d+)?', claim_text)
        if not numbers:
            return None
        
        target_num = numbers[0]
        
        # Look for exact number in chunk
        if target_num in chunk:
            return target_num
        
        # Look for similar numbers (within 10%)
        try:
            target_val = float(target_num)
            chunk_numbers = re.findall(r'\d+(?:\.\d+)?', chunk)
            
            for num in chunk_numbers:
                num_val = float(num)
                if abs(num_val - target_val) / target_val < 0.1:
                    return num
        except (ValueError, ZeroDivisionError):
            pass
        
        return None
    
    def _determine_confidence(
        self,
        validation: ClaimValidation,
        claim: Claim,
    ) -> ConfidenceLevel:
        """
        Determine confidence level based on evidence.
        
        Args:
            validation: Validation result
            claim: Original claim
            
        Returns:
            ConfidenceLevel: Confidence in the claim
        """
        if not validation.matched_evidence:
            return ConfidenceLevel.NOT_FOUND
        
        # Use best evidence match
        best_score = max(e.match_score for e in validation.matched_evidence)
        
        if best_score >= 0.95:
            return ConfidenceLevel.HIGH
        elif best_score >= 0.80:
            return ConfidenceLevel.MEDIUM
        else:
            return ConfidenceLevel.LOW
    
    def _generate_warnings(
        self,
        validation: ClaimValidation,
        claim: Claim,
    ) -> list[str]:
        """
        Generate warnings for ungrounded or low-confidence claims.
        
        Args:
            validation: Validation result
            claim: Original claim
            
        Returns:
            list[str]: Warning messages
        """
        warnings = []
        
        if validation.confidence == ConfidenceLevel.NOT_FOUND:
            warnings.append(f"No evidence found for claim: {claim.text}")
        elif validation.confidence == ConfidenceLevel.LOW:
            warnings.append(f"Weak evidence for claim: {claim.text}")
        
        # Check for suspicious numeric claims
        if claim.claim_type == ClaimType.NUMBER:
            if validation.confidence == ConfidenceLevel.NOT_FOUND:
                warnings.append("Numeric claim lacks supporting evidence - verify manually")
        
        # Check for certification claims
        if claim.claim_type == ClaimType.CERTIFICATION:
            if validation.confidence in [ConfidenceLevel.NOT_FOUND, ConfidenceLevel.LOW]:
                warnings.append(f"Certification '{claim.text}' not found in resume - consider removing")
        
        return warnings
    
    def get_validation_summary(self, validations: list[ClaimValidation]) -> dict:
        """
        Generate summary of validation results.
        
        Args:
            validations: List of claim validations
            
        Returns:
            dict: Summary statistics
        """
        total = len(validations)
        grounded = sum(1 for v in validations if v.is_grounded)
        high_confidence = sum(1 for v in validations if v.confidence == ConfidenceLevel.HIGH)
        medium_confidence = sum(1 for v in validations if v.confidence == ConfidenceLevel.MEDIUM)
        low_confidence = sum(1 for v in validations if v.confidence == ConfidenceLevel.LOW)
        not_found = total - grounded
        
        total_warnings = sum(len(v.warnings) for v in validations)
        
        return {
            "total_claims": total,
            "grounded_claims": grounded,
            "grounding_rate": round(grounded / total * 100, 2) if total > 0 else 0,
            "high_confidence": high_confidence,
            "medium_confidence": medium_confidence,
            "low_confidence": low_confidence,
            "not_found": not_found,
            "total_warnings": total_warnings,
        }
