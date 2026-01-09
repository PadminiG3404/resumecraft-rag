"""
Resume Aggregator: merges experience across multiple resumes.

Responsibilities:
- Pull chunks for each resume_id
- Normalize into canonical experience objects
- Remove duplicate bullets
- Produce aggregated resume text for downstream generation
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Tuple

from app.core.logging import get_logger
from app.domain.resume import ResumeChunk
from app.infra.db.repositories.chunk_repo import ChunkRepository

logger = get_logger(__name__)


@dataclass
class CanonicalExperience:
    company: str
    role: str
    years: str | None
    bullets: List[str]
    resume_id: str | None = None


class ResumeAggregator:
    """Aggregates role/experience chunks from multiple resumes into canonical entries."""

    def __init__(self, chunk_repo: ChunkRepository):
        self.chunk_repo = chunk_repo

    async def aggregate(self, resume_ids: List[str]) -> Tuple[List[CanonicalExperience], str]:
        """
        Build canonical experience list and aggregated text from multiple resumes.

        Returns: (canonical_experiences, aggregated_text)
        """
        all_experiences: List[CanonicalExperience] = []

        for rid in resume_ids:
            chunks = await self.chunk_repo.get_chunks_by_type(rid, "role_bullet")
            if not chunks:
                # fall back to any 'role' chunks
                chunks = await self.chunk_repo.get_chunks_by_type(rid, "role")

            for ch in chunks:
                bullets = self._split_bullets(ch.content)
                years = self._compute_years(ch)
                exp = CanonicalExperience(
                    company=ch.company or "",
                    role=ch.role or "",
                    years=years,
                    bullets=bullets,
                    resume_id=rid,
                )
                all_experiences.append(exp)

        # Deduplicate bullets across experiences
        deduped = self._dedupe_bullets(all_experiences)

        # Aggregate into text for prompts
        aggregated_text = self._format_aggregated_text(deduped)
        logger.info(f"Aggregator produced {len(deduped)} experiences, text length {len(aggregated_text)}")
        return deduped, aggregated_text

    def _split_bullets(self, text: str) -> List[str]:
        lines = []
        for line in (text or "").split("\n"):
            l = line.strip().lstrip("•-*→ ")
            if l:
                lines.append(l)
        return lines if lines else ([text] if text else [])

    def _compute_years(self, ch: ResumeChunk) -> str | None:
        # Best-effort: prefer explicit years_of_experience; else format dates
        if ch.years_of_experience:
            try:
                y = float(ch.years_of_experience)
                return f"{y:g} years"
            except Exception:
                pass
        if ch.start_date and ch.end_date:
            return f"{ch.start_date} – {ch.end_date}"
        if ch.start_date and not ch.end_date:
            return f"{ch.start_date} – Present"
        return None

    def _dedupe_bullets(self, experiences: List[CanonicalExperience]) -> List[CanonicalExperience]:
        seen: set[str] = set()
        result: List[CanonicalExperience] = []
        for exp in experiences:
            unique_bullets: List[str] = []
            for b in exp.bullets:
                key = self._fingerprint(b)
                if key not in seen:
                    seen.add(key)
                    unique_bullets.append(b)
            if unique_bullets:
                result.append(
                    CanonicalExperience(
                        company=exp.company,
                        role=exp.role,
                        years=exp.years,
                        bullets=unique_bullets,
                        resume_id=exp.resume_id,
                    )
                )
        return result

    def _fingerprint(self, text: str) -> str:
        return " ".join((text or "").lower().split())

    def _format_aggregated_text(self, experiences: List[CanonicalExperience]) -> str:
        lines: List[str] = []
        for exp in experiences:
            header = f"{exp.role} - {exp.company}"
            if exp.years:
                header += f" ({exp.years})"
            lines.append(header)
            for b in exp.bullets:
                lines.append(f"• {b}")
            lines.append("")
        return "\n".join(lines)
