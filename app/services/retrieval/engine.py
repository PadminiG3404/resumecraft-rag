"""
RAG retrieval engine for semantic search and ranking.
"""
import hashlib
import math
from dataclasses import dataclass
from typing import Optional

from app.core.config import settings
from app.core.logging import get_logger
from app.domain.job import JobAnalysis
from app.infra.vectorstore.base import BaseVectorStore, SearchResult

logger = get_logger(__name__)


@dataclass
class RetrievalResult:
    """Result from retrieval engine."""
    chunk_id: str
    content: str
    role: Optional[str]
    company: Optional[str]
    chunk_type: str
    relevance_score: float  # 0.0-1.0
    metadata: dict


class RetrievalEngine:
    """
    RAG retrieval engine with hybrid search and diversity.
    """
    
    def __init__(self, vector_store: BaseVectorStore):
        self.vector_store = vector_store
    
    async def retrieve_relevant_chunks(
        self,
        resume_id: str,
        job_analysis: JobAnalysis,
        query_embedding: list[float],
        k: int = 10,
        diversity_enabled: bool = True,
    ) -> list[RetrievalResult]:
        """
        Retrieve relevant resume chunks for a job.
        
        Args:
            resume_id: Resume to search in
            job_analysis: Job requirements
            query_embedding: Query vector for semantic search
            k: Number of results to return
            diversity_enabled: Apply MMR (Maximal Marginal Relevance)
            
        Returns:
            list[RetrievalResult]: Ranked and filtered results
        """
        # Search vector store
        filters = {"resume_id": resume_id}
        search_results = await self.vector_store.search(
            query_vector=query_embedding,
            k=min(k * 3, 30),  # Get more to filter and rank
            filters=filters,
        )
        
        # Rank and filter results
        ranked_results = []
        for result in search_results:
            # Calculate relevance score
            relevance_score = self._calculate_relevance(
                result,
                job_analysis,
            )
            
            ranked_results.append({
                "result": result,
                "relevance_score": relevance_score,
                "metadata": result.metadata,
            })
        
        # Sort by relevance
        ranked_results.sort(key=lambda x: x["relevance_score"], reverse=True)
        
        # Apply diversity (MMR)
        if diversity_enabled and len(ranked_results) > 1:
            final_results = self._apply_mmr(ranked_results, k)
        else:
            final_results = ranked_results[:k]
        
        # Convert to RetrievalResult
        retrieval_results = [
            RetrievalResult(
                chunk_id=r["result"].chunk_id,
                content=r["result"].content,
                role=r["metadata"].get("role"),
                company=r["metadata"].get("company"),
                chunk_type=r["metadata"].get("chunk_type", "unknown"),
                relevance_score=r["relevance_score"],
                metadata=r["metadata"],
            )
            for r in final_results
        ]
        
        logger.info(f"Retrieved {len(retrieval_results)} relevant chunks")
        return retrieval_results
    
    def _calculate_relevance(
        self,
        search_result: SearchResult,
        job_analysis: JobAnalysis,
    ) -> float:
        """
        Calculate relevance score for a chunk.
        Combines semantic similarity with keyword matching.
        
        Args:
            search_result: Search result from vector store
            job_analysis: Job requirements
            
        Returns:
            float: Relevance score (0.0-1.0)
        """
        # Base semantic similarity
        semantic_score = search_result.similarity_score
        
        # Bonus for exact keyword matches
        content_lower = search_result.content.lower()
        keyword_bonus = 0.0
        
        # Check for must-have skills
        for skill in job_analysis.hard_skills:
            if skill.lower() in content_lower:
                keyword_bonus += 0.05
        
        # Check for role relevance
        if job_analysis.role and job_analysis.role.lower() in content_lower:
            keyword_bonus += 0.15
        
        # Cap bonus at 0.2
        keyword_bonus = min(keyword_bonus, 0.2)
        
        # Combined score: 80% semantic, 20% keywords
        final_score = (semantic_score * 0.8) + (keyword_bonus * 0.2)
        
        return min(final_score, 1.0)
    
    def _apply_mmr(
        self,
        ranked_results: list[dict],
        k: int,
        lambda_param: float = 0.5,
    ) -> list[dict]:
        """
        Apply Maximal Marginal Relevance (MMR) for diversity.
        
        Args:
            ranked_results: Ranked results with relevance scores
            k: Number of results to return
            lambda_param: Balance between relevance (1.0) and diversity (0.0)
            
        Returns:
            list[dict]: Diverse subset of results
        """
        selected = []
        remaining = list(ranked_results)
        
        # Always select top result
        if remaining:
            top = remaining.pop(0)
            selected.append(top)
        
        # Iteratively select results with MMR score
        while remaining and len(selected) < k:
            best_mmr_score = -1
            best_idx = 0
            
            for i, candidate in enumerate(remaining):
                relevance = candidate["relevance_score"]
                
                # Calculate diversity (minimum distance to selected)
                diversity = float('inf')
                for selected_item in selected:
                    # Simple diversity: penalize similar chunk types
                    if candidate["metadata"].get("chunk_type") == selected_item["metadata"].get("chunk_type"):
                        distance = 0.3
                    else:
                        distance = 1.0
                    diversity = min(diversity, distance)
                
                # MMR score
                mmr_score = lambda_param * relevance + (1 - lambda_param) * diversity
                
                if mmr_score > best_mmr_score:
                    best_mmr_score = mmr_score
                    best_idx = i
            
            selected.append(remaining.pop(best_idx))
        
        return selected
    
    async def retrieve_for_section(
        self,
        resume_id: str,
        section_type: str,
        query_embedding: list[float],
        k: int = 5,
    ) -> list[RetrievalResult]:
        """
        Retrieve chunks for a specific section type.
        
        Args:
            resume_id: Resume to search
            section_type: Type of section (summary, skills, experience)
            query_embedding: Query vector
            k: Number of results
            
        Returns:
            list[RetrievalResult]: Relevant chunks for section
        """
        # Search for specific chunk types
        filters = {
            "resume_id": resume_id,
            "section_type": section_type,
        }
        
        search_results = await self.vector_store.search(
            query_vector=query_embedding,
            k=k,
            filters=filters,
        )
        
        # Convert to RetrievalResult
        results = [
            RetrievalResult(
                chunk_id=r.chunk_id,
                content=r.content,
                role=r.metadata.get("role"),
                company=r.metadata.get("company"),
                chunk_type=r.metadata.get("chunk_type", section_type),
                relevance_score=r.similarity_score,
                metadata=r.metadata,
            )
            for r in search_results
        ]
        
        return results


class EmbeddingService:
    """Service for generating embeddings with graceful fallbacks."""

    def __init__(self, llm_client, embedding_model: str | None = None, dimension: int = 1536):
        self.llm_client = llm_client
        self.embedding_model = embedding_model or settings.EMBEDDING_DEPLOYMENT
        self.dimension = dimension
        self.cache: dict[str, list[float]] = {}

    async def embed_text(self, text: str) -> list[float]:
        if text in self.cache:
            return self.cache[text]

        embedding: list[float] | None = None

        if self.llm_client:
            try:
                embedding = await self.llm_client.generate_embedding(
                    text=text,
                    model=self.embedding_model,
                )
            except NotImplementedError:
                logger.warning("LLM client does not implement embeddings; using fallback vector")
            except Exception as exc:
                logger.warning(f"Embedding provider error: {exc}. Falling back to deterministic vector")

        if embedding is None:
            embedding = self._fallback_embedding(text)

        self.cache[text] = embedding
        return embedding

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed_text(text) for text in texts]

    def _fallback_embedding(self, text: str) -> list[float]:
        """Generate deterministic embedding when provider is unavailable."""
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        values: list[float] = []
        seed = digest
        while len(values) < self.dimension:
            for byte in seed:
                normalized = (byte / 255.0) * 2 - 1
                values.append(normalized)
                if len(values) >= self.dimension:
                    break
            seed = hashlib.sha256(seed).digest()
        return values
