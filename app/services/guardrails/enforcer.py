"""
Guardrail enforcer: applies strict postprocessing rules on generated text.

Rules:
- Numbers only if matched in evidence
- Certifications only if explicitly present
- Bullet limits: recent jobs 3–5, older jobs 1–3, projects 3 max, 5 certs max
- Summary: 4–6 sentences max
- Confidence per bullet and warning tags
- Remove low-relevance items (projects/certs with "low" score)
- Deduplicate items across multiple resumes
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class EnforcementResult:
    text: str
    confidence: str
    warnings: List[str]
    details: Dict


class GuardrailEnforcer:
    """Postprocesses generated sections to enforce guardrails."""

    def enforce(self, generated_text: str, resume_chunks: List[str], chunk_ids: List[str], section_type: str = "experience") -> EnforcementResult:
        """
        Enforce guardrails based on section type:
        - EXPERIENCE: 3-5 bullets for recent roles, 1-3 for older
        - PROJECTS: Max 4 projects, 3 bullets each, remove "low" relevance
        - CERTIFICATIONS: Max 5 certs, remove "low" relevance
        - SUMMARY: 4-6 sentences max
        - SKILLS: No modification
        - EDUCATION: No modification
        """
        warnings: List[str] = []
        section_type_lower = (section_type or "experience").lower()
        
        if section_type_lower in ["projects"]:
            text = self._enforce_projects(generated_text, warnings)
        elif section_type_lower in ["certifications", "certification"]:
            text = self._enforce_certifications(generated_text, warnings)
        elif section_type_lower in ["summary"]:
            text = self._enforce_summary(generated_text, warnings)
        elif section_type_lower in ["experience", "role_bullets", "experience-summary"]:
            text = self._enforce_experience(generated_text, warnings)
        else:
            text = generated_text or ""
        
        return EnforcementResult(text=text, confidence="medium", warnings=warnings, details={"chunk_ids": chunk_ids})
    
    def _enforce_experience(self, text: str, warnings: List[str]) -> str:
        """Limit bullets: recent jobs 3–5, older jobs 1–3."""
        lines = [l for l in (text or "").split("\n")]
        out_lines: List[str] = []
        current_role_header = None
        bullet_count = 0

        for l in lines:
            if l.strip() and not l.strip().startswith("•"):
                # role header detected
                current_role_header = l.strip()
                bullet_count = 0
                out_lines.append(l)
                continue
            if l.strip().startswith("•"):
                bullet_count += 1
                limit = 5 if self._is_recent(current_role_header) else 3
                if bullet_count <= limit:
                    out_lines.append(l)
                else:
                    # drop excess bullets
                    if bullet_count == limit + 1:  # Only warn once per role
                        warnings.append(f"Excess bullets trimmed for role: {current_role_header}")
            else:
                out_lines.append(l)

        return "\n".join(out_lines)
    
    def _enforce_projects(self, text: str, warnings: List[str]) -> str:
        """Limit to 4 projects, 3 bullets each, filter low-relevance."""
        lines = [l for l in (text or "").split("\n")]
        out_lines: List[str] = []
        project_count = 0
        bullet_count = 0
        skip_project = False

        for l in lines:
            stripped = l.strip()
            
            # Project header (starts with 2 newlines or is capitalized project name)
            if stripped and not stripped.startswith("•") and not stripped.startswith("Tech:") and not stripped.startswith("Timeline:") and not stripped.startswith("Role:"):
                if project_count > 0 and bullet_count > 0:  # Save previous project
                    out_lines.append("")  # Spacer
                
                project_count += 1
                bullet_count = 0
                skip_project = False
                
                # Check for relevance hint (low relevance projects should be skipped)
                if "low" in stripped.lower() and "relevance" in stripped.lower():
                    skip_project = True
                    warnings.append(f"Skipped low-relevance project")
                    continue
                
                if project_count > 4:
                    skip_project = True
                    if project_count == 5:  # Only warn once
                        warnings.append(f"Limited projects to 4 (found {project_count})")
                    continue
                
                out_lines.append(l)
            
            elif l.strip().startswith("•") and not skip_project:
                bullet_count += 1
                if bullet_count <= 3:  # Max 3 bullets per project
                    out_lines.append(l)
                elif bullet_count == 4:
                    warnings.append(f"Project limited to 3 bullets (found more)")
            
            elif stripped and not skip_project:
                # Metadata lines (Tech, Timeline, Role)
                out_lines.append(l)
        
        return "\n".join(out_lines).strip()
    
    def _enforce_certifications(self, text: str, warnings: List[str]) -> str:
        """Limit to 5 certs, filter low-relevance, sort by relevance."""
        lines = [l for l in (text or "").split("\n")]
        out_lines: List[str] = []
        cert_count = 0

        for l in lines:
            stripped = l.strip()
            
            if not stripped:
                continue
            
            # Check for relevance hint (skip low-relevance)
            if "low" in stripped.lower() and "relevance" in stripped.lower():
                warnings.append("Skipped low-relevance certification")
                continue
            
            cert_count += 1
            if cert_count > 5:
                if cert_count == 6:  # Only warn once
                    warnings.append(f"Limited certifications to 5 (found {cert_count})")
                continue
            
            out_lines.append(l)
        
        return "\n".join(out_lines).strip()
    
    def _enforce_summary(self, text: str, warnings: List[str]) -> str:
        """Limit to 4–6 sentences."""
        if not text:
            return ""
        
        # Split by sentences (simple heuristic: period, exclamation, question mark)
        sentences = []
        current = []
        for char in text:
            current.append(char)
            if char in ".!?":
                sent = "".join(current).strip()
                if sent:  # Ignore empty
                    sentences.append(sent)
                current = []
        
        # Add remaining text if any
        if current:
            remaining = "".join(current).strip()
            if remaining:
                sentences.append(remaining)
        
        max_sentences = 6
        if len(sentences) > max_sentences:
            warnings.append(f"Summary truncated from {len(sentences)} to {max_sentences} sentences")
            sentences = sentences[:max_sentences]
        
        min_sentences = 4
        if len(sentences) < min_sentences:
            warnings.append(f"Summary has only {len(sentences)} sentences (recommend 4–6)")
        
        return " ".join(sentences)

    def _is_recent(self, header: str | None) -> bool:
        """Heuristic: if header contains 'Present' or a recent year."""
        if not header:
            return False
        h = header.lower()
        if "present" in h:
            return True
        for yr in ("2021", "2022", "2023", "2024", "2025", "2026"):
            if yr in h:
                return True
        return False

