"""
Evaluation scores repository.
"""
from typing import Optional
from uuid import uuid4
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.domain.evaluation import EvaluationScore
from app.infra.db.models.evaluation import EvaluationScoreModel

logger = get_logger(__name__)


class EvaluationRepository:
    """Repository for evaluation scores."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_score(self, score: EvaluationScore) -> EvaluationScore:
        """
        Create a new evaluation score.
        
        Args:
            score: Evaluation score to create
            
        Returns:
            EvaluationScore: Created score
        """
        model = EvaluationScoreModel(
            id=score.id or str(uuid4()),
            section_id=score.section_id,
            generation_run_id=score.generation_run_id,
            groundedness_score=score.groundedness_score,
            relevance_score=score.relevance_score,
            coherence_score=score.coherence_score,
            fluency_score=score.fluency_score,
            overall_score=score.overall_score or score.calculate_overall_score(),
            comments=score.comments,
            evaluator_id=score.evaluator_id,
        )
        
        self.db.add(model)
        await self.db.commit()
        await self.db.refresh(model)
        
        logger.info(f"Created evaluation score: {model.id}")
        
        return self._to_domain(model)
    
    async def get_by_id(self, score_id: str) -> Optional[EvaluationScore]:
        """
        Get evaluation score by ID.
        
        Args:
            score_id: Score ID
            
        Returns:
            Optional[EvaluationScore]: Score if found
        """
        result = await self.db.execute(
            select(EvaluationScoreModel).where(EvaluationScoreModel.id == score_id)
        )
        model = result.scalar_one_or_none()
        
        return self._to_domain(model) if model else None
    
    async def get_by_section_id(self, section_id: str) -> list[EvaluationScore]:
        """
        Get all evaluation scores for a section.
        
        Args:
            section_id: Section ID
            
        Returns:
            list[EvaluationScore]: List of scores
        """
        result = await self.db.execute(
            select(EvaluationScoreModel)
            .where(EvaluationScoreModel.section_id == section_id)
            .order_by(EvaluationScoreModel.created_at.desc())
        )
        models = result.scalars().all()
        
        return [self._to_domain(m) for m in models]
    
    async def get_by_run_id(self, run_id: str) -> list[EvaluationScore]:
        """
        Get all evaluation scores for a generation run.
        
        Args:
            run_id: Generation run ID
            
        Returns:
            list[EvaluationScore]: List of scores
        """
        result = await self.db.execute(
            select(EvaluationScoreModel)
            .where(EvaluationScoreModel.generation_run_id == run_id)
            .order_by(EvaluationScoreModel.created_at.desc())
        )
        models = result.scalars().all()
        
        return [self._to_domain(m) for m in models]
    
    async def get_by_evaluator(self, evaluator_id: str) -> list[EvaluationScore]:
        """
        Get all scores by a specific evaluator.
        
        Args:
            evaluator_id: Evaluator ID
            
        Returns:
            list[EvaluationScore]: List of scores
        """
        result = await self.db.execute(
            select(EvaluationScoreModel)
            .where(EvaluationScoreModel.evaluator_id == evaluator_id)
            .order_by(EvaluationScoreModel.created_at.desc())
        )
        models = result.scalars().all()
        
        return [self._to_domain(m) for m in models]
    
    async def update_score(
        self,
        score_id: str,
        groundedness: Optional[float] = None,
        relevance: Optional[float] = None,
        coherence: Optional[float] = None,
        fluency: Optional[float] = None,
        comments: Optional[str] = None,
    ) -> Optional[EvaluationScore]:
        """
        Update an evaluation score.
        
        Args:
            score_id: Score ID
            groundedness: New groundedness score
            relevance: New relevance score
            coherence: New coherence score
            fluency: New fluency score
            comments: New comments
            
        Returns:
            Optional[EvaluationScore]: Updated score
        """
        result = await self.db.execute(
            select(EvaluationScoreModel).where(EvaluationScoreModel.id == score_id)
        )
        model = result.scalar_one_or_none()
        
        if not model:
            return None
        
        if groundedness is not None:
            model.groundedness_score = groundedness
        if relevance is not None:
            model.relevance_score = relevance
        if coherence is not None:
            model.coherence_score = coherence
        if fluency is not None:
            model.fluency_score = fluency
        if comments is not None:
            model.comments = comments
        
        # Recalculate overall score
        model.overall_score = (
            model.groundedness_score +
            model.relevance_score +
            model.coherence_score +
            model.fluency_score
        ) / 4.0
        
        await self.db.commit()
        await self.db.refresh(model)
        
        logger.info(f"Updated evaluation score: {score_id}")
        
        return self._to_domain(model)
    
    async def delete_score(self, score_id: str) -> bool:
        """
        Delete an evaluation score.
        
        Args:
            score_id: Score ID
            
        Returns:
            bool: True if deleted
        """
        result = await self.db.execute(
            select(EvaluationScoreModel).where(EvaluationScoreModel.id == score_id)
        )
        model = result.scalar_one_or_none()
        
        if not model:
            return False
        
        await self.db.delete(model)
        await self.db.commit()
        
        logger.info(f"Deleted evaluation score: {score_id}")
        
        return True
    
    def _to_domain(self, model: EvaluationScoreModel) -> EvaluationScore:
        """Convert database model to domain entity."""
        return EvaluationScore(
            id=model.id,
            section_id=model.section_id,
            generation_run_id=model.generation_run_id,
            groundedness_score=model.groundedness_score,
            relevance_score=model.relevance_score,
            coherence_score=model.coherence_score,
            fluency_score=model.fluency_score,
            overall_score=model.overall_score,
            comments=model.comments,
            evaluator_id=model.evaluator_id,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
