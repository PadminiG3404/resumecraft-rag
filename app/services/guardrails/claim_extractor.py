"""
Claim extraction service for groundedness verification.
Extracts numbers, certifications, tools, and leadership terms.
"""
import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from app.core.logging import get_logger

logger = get_logger(__name__)


class ClaimType(str, Enum):
    """Types of claims that can be extracted."""
    NUMBER = "number"
    CERTIFICATION = "certification"
    TOOL = "tool"
    LEADERSHIP = "leadership"


@dataclass
class Claim:
    """
    Extracted claim from text.
    """
    claim_type: ClaimType
    text: str
    location: int  # Character position in original text
    confidence: float = 0.8  # Confidence that this is actually a claim


class ClaimExtractor:
    """
    Extracts structured claims from generated text.
    """
    
    # Common certification patterns
    CERTIFICATION_PATTERNS = [
        r'\b(?:AWS|Azure|GCP|Google Cloud)\s+(?:Certified|Certification)?\s*(?:Solutions Architect|Developer|Administrator|SysOps|DevOps|Database|Security|Machine Learning|Data Analytics|Associate|Professional)',
        r'\b(?:AWS|Azure|GCP)\b',
        r'\b(?:PMP|CISPM|CCNA|CCNP|CCIE|CompTIA)\b',
        r'\b(?:Certified\s+(?:Kubernetes|Scrum|Agile|SAFe))',
        r'\b(?:CEH|OSCP|GIAC|Security\+)\b',
        r'\b(?:Oracle|Salesforce|Microsoft|Adobe)\s+Certified',
        r'\b(?:Six Sigma|Black Belt|Green Belt)\b',
        r'\b(?:PH\.D\.|M\.S\.|M\.A\.|B\.S\.|B\.A\.)\b',
    ]
    
    # Common tools and technologies
    TOOL_PATTERNS = [
        r'\b(?:Python|JavaScript|TypeScript|Java|C\+\+|C#|Go|Rust|Ruby|PHP|Swift|Kotlin)\b',
        r'\b(?:React|Angular|Vue|Svelte|Next\.js|Nuxt|Express|Django|Flask|FastAPI)\b',
        r'\b(?:AWS|Azure|GCP|Google Cloud|Kubernetes|Docker|Terraform)\b',
        r'\b(?:PostgreSQL|MySQL|MongoDB|Redis|Elasticsearch|DynamoDB|Firestore)\b',
        r'\b(?:GitHub|GitLab|Bitbucket|Jenkins|CircleCI|GitHub Actions)\b',
        r'\b(?:Slack|Jira|Confluence|Asana|Monday|Notion)\b',
        r'\b(?:Tableau|Power BI|Looker|Grafana|DataDog|Prometheus)\b',
        r'\b(?:Apache|Spark|Hadoop|Kafka|Airflow|dbt)\b',
    ]
    
    # Leadership and seniority terms
    LEADERSHIP_PATTERNS = [
        r'\b(?:led|managed|headed|directed|oversaw|supervised)\s+(?:team|group|department|initiative)',
        r'\b(?:team lead|tech lead|engineering lead|architect|principal|director|manager|senior|staff)',
        r'\b(?:mentored|coached|trained|guided)\s+(?:\d+\s+)?(?:engineers|developers|team members)',
        r'\b(?:led\s+(?:cross-functional|global|distributed))\s+team',
        r'\b(?:vision|strategy|roadmap|architecture|design)\s+(?:for|of)\s+(?:team|company|product)',
    ]
    
    # Number patterns (excluding dates)
    NUMBER_PATTERNS = [
        r'(?<!\d)(?:improved|increased|reduced|achieved|decreased|grew|boosted).*?by\s+(\d+(?:\.\d+)?)\%',
        r'(?<!\d)(?:served|supported|worked with|impacted)\s+(\d+(?:\,\d{3})*\+?)\s+(?:customers|users|clients|employees)',
        r'(?<!\d)(\d+(?:\.\d+)?)\s*(?:billion|million|thousand|k|m|b)\s+(?:in|of)\s+(?:revenue|funding|savings)',
        r'(?<!\d)(?:team of|led|managed)\s+(\d+\+?)\s+(?:engineers|developers|people)',
        r'(?<!\d)(\d+)\s*(?:year|month)\s+(?:reduction|improvement|growth)',
    ]
    
    def __init__(self):
        self.compiled_cert_patterns = [re.compile(p, re.IGNORECASE) for p in self.CERTIFICATION_PATTERNS]
        self.compiled_tool_patterns = [re.compile(p, re.IGNORECASE) for p in self.TOOL_PATTERNS]
        self.compiled_lead_patterns = [re.compile(p, re.IGNORECASE) for p in self.LEADERSHIP_PATTERNS]
        self.compiled_number_patterns = [re.compile(p, re.IGNORECASE) for p in self.NUMBER_PATTERNS]
    
    def extract_claims(self, text: str) -> list[Claim]:
        """
        Extract all claims from text.
        
        Args:
            text: Text to extract claims from
            
        Returns:
            list[Claim]: Extracted claims
        """
        claims = []
        
        # Extract certifications
        claims.extend(self._extract_certifications(text))
        
        # Extract tools
        claims.extend(self._extract_tools(text))
        
        # Extract leadership terms
        claims.extend(self._extract_leadership(text))
        
        # Extract numbers
        claims.extend(self._extract_numbers(text))
        
        # Sort by location
        claims.sort(key=lambda c: c.location)
        
        logger.info(f"Extracted {len(claims)} claims from text")
        return claims
    
    def _extract_certifications(self, text: str) -> list[Claim]:
        """Extract certification claims."""
        claims = []
        
        for pattern in self.compiled_cert_patterns:
            for match in pattern.finditer(text):
                claims.append(Claim(
                    claim_type=ClaimType.CERTIFICATION,
                    text=match.group(0),
                    location=match.start(),
                    confidence=0.85,
                ))
        
        return claims
    
    def _extract_tools(self, text: str) -> list[Claim]:
        """Extract tool/technology claims."""
        claims = []
        
        for pattern in self.compiled_tool_patterns:
            for match in pattern.finditer(text):
                claims.append(Claim(
                    claim_type=ClaimType.TOOL,
                    text=match.group(0),
                    location=match.start(),
                    confidence=0.9,
                ))
        
        return claims
    
    def _extract_leadership(self, text: str) -> list[Claim]:
        """Extract leadership/seniority claims."""
        claims = []
        
        for pattern in self.compiled_lead_patterns:
            for match in pattern.finditer(text):
                claims.append(Claim(
                    claim_type=ClaimType.LEADERSHIP,
                    text=match.group(0),
                    location=match.start(),
                    confidence=0.75,
                ))
        
        return claims
    
    def _extract_numbers(self, text: str) -> list[Claim]:
        """Extract numeric claims (impact metrics, team sizes, etc.)."""
        claims = []
        
        for pattern in self.compiled_number_patterns:
            for match in pattern.finditer(text):
                # Get the full match with context
                start = max(0, match.start() - 20)
                end = min(len(text), match.end() + 20)
                context = text[start:end].strip()
                
                claims.append(Claim(
                    claim_type=ClaimType.NUMBER,
                    text=context,
                    location=match.start(),
                    confidence=0.8,
                ))
        
        return claims
    
    def categorize_claims(self, claims: list[Claim]) -> dict[ClaimType, list[Claim]]:
        """
        Group claims by type.
        
        Args:
            claims: List of claims
            
        Returns:
            dict mapping ClaimType to list of claims
        """
        categorized = {ct: [] for ct in ClaimType}
        
        for claim in claims:
            categorized[claim.claim_type].append(claim)
        
        return categorized
    
    def deduplicate_claims(self, claims: list[Claim]) -> list[Claim]:
        """
        Remove duplicate claims.
        
        Args:
            claims: List of claims
            
        Returns:
            list[Claim]: Deduplicated claims
        """
        seen = set()
        unique = []
        
        for claim in claims:
            # Use lowercase text as key
            key = (claim.claim_type, claim.text.lower())
            if key not in seen:
                seen.add(key)
                unique.append(claim)
        
        return unique
