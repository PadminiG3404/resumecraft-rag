"""
Guardrails checker for enforcing content rules.
Validates generated content against predefined rules before delivery.
"""
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from app.core.logging import get_logger
from app.services.guardrails.claim_extractor import ClaimExtractor, Claim, ClaimType
from app.services.guardrails.evidence_validator import EvidenceValidator, ConfidenceLevel

logger = get_logger(__name__)


class RuleViolation(str, Enum):
    """Types of rule violations."""
    UNSUPPORTED_NUMBER = "unsupported_number"
    UNSUPPORTED_CERTIFICATION = "unsupported_certification"
    UNSUPPORTED_METRIC = "unsupported_metric"
    INFERRED_IMPACT = "inferred_impact"
    LOW_CONFIDENCE_CLAIM = "low_confidence_claim"


@dataclass
class ValidationRule:
    """A validation rule with severity."""
    rule_type: RuleViolation
    severity: str  # "error", "warning"
    description: str
    enabled: bool = True


@dataclass
class GuardrailResult:
    """Result of guardrail validation."""
    passed: bool
    violations: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    confidence_score: str = "MEDIUM"  # HIGH, MEDIUM, LOW
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "passed": self.passed,
            "violations": self.violations,
            "warnings": self.warnings,
            "confidence_score": self.confidence_score,
            "metadata": self.metadata,
        }


class GuardrailsChecker:
    """
    Enforces guardrails on generated content.
    
    Rules enforced:
    1. No numbers/metrics unless explicitly retrieved from resume
    2. No certifications unless present in parsed text
    3. No inferred impact metrics (e.g., "increased profit") without evidence
    4. All claims must have confidence score
    5. Reject low-confidence hallucinated claims
    """
    
    # Keywords indicating impact/metrics claims that need evidence
    IMPACT_KEYWORDS = [
        r'\bincreased\b.*\bby\b.*%',
        r'\breduced\b.*\bby\b.*%',
        r'\bimproved\b.*\bby\b.*%',
        r'\bsaved\b.*\$',
        r'\bgenerated\b.*\brevenue',
        r'\bgrew\b.*\bto\b',
        r'\bscaled\b.*\bfrom\b.*\bto\b',
        r'\bachieved\b.*%',
    ]
    
    # Certification keywords
    CERTIFICATION_KEYWORDS = [
        r'\b(?:AWS|Azure|GCP|Google Cloud)\s+Certified',
        r'\bCertified\s+(?:Kubernetes|Scrum|Agile)',
        r'\b(?:PMP|CISPM|CCNA|CCNP)\b',
        r'\b(?:Ph\.?D\.?|M\.S\.?|MBA)\b',
    ]
    
    def __init__(
        self,
        enforce_numbers: bool = True,
        enforce_certifications: bool = True,
        enforce_metrics: bool = True,
        minimum_confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM,
    ):
        """
        Initialize guardrails checker.
        
        Args:
            enforce_numbers: Enforce evidence for numbers
            enforce_certifications: Enforce evidence for certifications
            enforce_metrics: Enforce evidence for impact metrics
            minimum_confidence: Minimum confidence level required
        """
        self.enforce_numbers = enforce_numbers
        self.enforce_certifications = enforce_certifications
        self.enforce_metrics = enforce_metrics
        self.minimum_confidence = minimum_confidence
        
        self.claim_extractor = ClaimExtractor()
        self.evidence_validator = EvidenceValidator()
        
        # Compile patterns
        self.impact_patterns = [re.compile(p, re.IGNORECASE) for p in self.IMPACT_KEYWORDS]
        self.cert_patterns = [re.compile(p, re.IGNORECASE) for p in self.CERTIFICATION_KEYWORDS]
    
    async def validate(
        self,
        generated_text: str,
        resume_chunks: list[str],
        chunk_ids: list[str],
        resume_full_text: Optional[str] = None,
    ) -> GuardrailResult:
        """
        Validate generated text against guardrails.
        
        Args:
            generated_text: Text to validate
            resume_chunks: Retrieved resume chunks
            chunk_ids: Chunk IDs
            resume_full_text: Full resume text for certification check
            
        Returns:
            GuardrailResult: Validation result
        """
        logger.info(f"Running guardrails on {len(generated_text)} chars of text")
        
        result = GuardrailResult(passed=True)
        
        # Extract claims
        claims = self.claim_extractor.extract_claims(generated_text)
        claims = self.claim_extractor.deduplicate_claims(claims)
        
        logger.info(f"Extracted {len(claims)} claims for validation")
        
        # Validate each claim
        for claim in claims:
            validation = await self.evidence_validator.validate_claim(
                claim,
                resume_chunks,
                chunk_ids,
            )
            
            # Check numbers rule
            if self.enforce_numbers and claim.claim_type == ClaimType.NUMBER:
                if not validation.is_grounded:
                    result.violations.append({
                        "rule": RuleViolation.UNSUPPORTED_NUMBER,
                        "severity": "error",
                        "claim": claim.text,
                        "message": "Number/metric found without supporting evidence",
                    })
                elif validation.confidence == ConfidenceLevel.LOW:
                    result.warnings.append(
                        f"Low confidence number: {claim.text}"
                    )
            
            # Check certification rule
            if self.enforce_certifications and claim.claim_type == ClaimType.CERTIFICATION:
                # Check against full resume text if available
                if resume_full_text:
                    if not self._certification_in_resume(claim.text, resume_full_text):
                        result.violations.append({
                            "rule": RuleViolation.UNSUPPORTED_CERTIFICATION,
                            "severity": "error",
                            "claim": claim.text,
                            "message": "Certification not found in original resume",
                        })
                elif not validation.is_grounded:
                    result.violations.append({
                        "rule": RuleViolation.UNSUPPORTED_CERTIFICATION,
                        "severity": "warning",
                        "claim": claim.text,
                        "message": "Certification not verified in retrieved chunks",
                    })
        
        # Check impact metrics
        if self.enforce_metrics:
            impact_violations = self._check_impact_metrics(
                generated_text,
                resume_chunks,
                chunk_ids,
            )
            result.violations.extend(impact_violations)
        
        # Calculate confidence
        if result.violations:
            error_count = sum(1 for v in result.violations if v["severity"] == "error")
            if error_count > 0:
                result.confidence_score = "LOW"
            else:
                result.confidence_score = "MEDIUM"
        else:
            result.confidence_score = "HIGH"
        
        # Determine pass/fail
        error_violations = [v for v in result.violations if v["severity"] == "error"]
        result.passed = len(error_violations) == 0
        
        result.metadata = {
            "total_claims": len(claims),
            "grounded_claims": sum(1 for c in claims if self._is_claim_grounded(c, resume_chunks, chunk_ids)),
            "impact_checks": len(impact_violations),
        }
        
        logger.info(
            f"Guardrails result: passed={result.passed}, "
            f"violations={len(result.violations)}, warnings={len(result.warnings)}"
        )
        
        return result
    
    def _certification_in_resume(self, cert_text: str, resume_text: str) -> bool:
        """Check if certification exists in resume text."""
        # Normalize both texts
        cert_lower = cert_text.lower()
        resume_lower = resume_text.lower()
        
        # Check for direct match
        if cert_lower in resume_lower:
            return True
        
        # Check for partial matches
        cert_words = set(cert_lower.split())
        resume_words = set(resume_lower.split())
        
        # If most cert words are in resume, consider it present
        if len(cert_words) > 0:
            overlap = len(cert_words & resume_words) / len(cert_words)
            return overlap > 0.6
        
        return False
    
    def _check_impact_metrics(
        self,
        text: str,
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> list[dict]:
        """
        Check for unsupported impact metrics.
        
        Args:
            text: Text to check
            resume_chunks: Resume chunks
            chunk_ids: Chunk IDs
            
        Returns:
            list[dict]: List of violations
        """
        violations = []
        
        for pattern in self.impact_patterns:
            matches = pattern.finditer(text)
            for match in matches:
                impact_claim = match.group(0)
                
                # Check if this impact is supported by resume
                is_supported = any(
                    self._fuzzy_contains(impact_claim, chunk)
                    for chunk in resume_chunks
                )
                
                if not is_supported:
                    violations.append({
                        "rule": RuleViolation.INFERRED_IMPACT,
                        "severity": "error",
                        "claim": impact_claim,
                        "message": f"Impact metric without evidence: {impact_claim}",
                    })
        
        return violations
    
    def _fuzzy_contains(self, claim: str, chunk: str, threshold: float = 0.7) -> bool:
        """Check if claim is fuzzily contained in chunk."""
        claim_lower = claim.lower()
        chunk_lower = chunk.lower()
        
        # Direct match
        if claim_lower in chunk_lower:
            return True
        
        # Check for key numbers/percentages
        claim_numbers = re.findall(r'\d+(?:\.\d+)?', claim)
        if claim_numbers:
            for num in claim_numbers:
                if num in chunk:
                    return True
        
        return False
    
    async def _is_claim_grounded(
        self,
        claim: Claim,
        resume_chunks: list[str],
        chunk_ids: list[str],
    ) -> bool:
        """Check if a claim is grounded."""
        validation = await self.evidence_validator.validate_claim(
            claim,
            resume_chunks,
            chunk_ids,
        )
        return validation.is_grounded


# Predefined guardrail rules
DEFAULT_RULES = [
    ValidationRule(
        rule_type=RuleViolation.UNSUPPORTED_NUMBER,
        severity="error",
        description="Numbers and metrics must be retrieved from resume chunks",
    ),
    ValidationRule(
        rule_type=RuleViolation.UNSUPPORTED_CERTIFICATION,
        severity="error",
        description="Certifications must be present in the original resume",
    ),
    ValidationRule(
        rule_type=RuleViolation.INFERRED_IMPACT,
        severity="error",
        description="Impact metrics (profit, revenue, growth) must have evidence",
    ),
    ValidationRule(
        rule_type=RuleViolation.LOW_CONFIDENCE_CLAIM,
        severity="warning",
        description="Claims with low confidence should be reviewed",
    ),
]
