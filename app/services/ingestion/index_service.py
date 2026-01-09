"""Resume indexing pipeline for chunking and embedding."""
from pathlib import Path
from typing import Optional

from app.core.config import settings
from app.core.errors import ParsingError
from app.core.logging import get_logger
from app.domain.resume import Resume, ResumeChunk
from app.infra.db.repositories.chunk_repo import ChunkRepository
from app.infra.llm.openai_client import OpenAIClient
from app.infra.vectorstore.base import BaseVectorStore, VectorStoreFactory
from app.services.ingestion.chunker import SemanticChunker
from app.services.ingestion.parser import ParsingService, ParsedSection
from app.services.retrieval.engine import EmbeddingService

logger = get_logger(__name__)


class ResumeIndexingService:
    """Coordinates parsing, chunking, embeddings, and vector upserts."""

    def __init__(
        self,
        chunk_repo: ChunkRepository,
        vector_store: Optional[BaseVectorStore] = None,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store_type: Optional[str] = None,
    ):
        self.chunk_repo = chunk_repo
        self.parsing_service = ParsingService()
        self.chunker = SemanticChunker()
        self.embedding_service = embedding_service or EmbeddingService(OpenAIClient())
        self.vector_store = vector_store or VectorStoreFactory.create(
            store_type=(vector_store_type or settings.VECTOR_STORE_TYPE or "memory"),
            endpoint=settings.AZURE_SEARCH_ENDPOINT,
            api_key=settings.AZURE_SEARCH_API_KEY,
            index_name=settings.AZURE_SEARCH_INDEX,
        )

    async def index_resume(self, resume: Resume, force_reindex: bool = False) -> dict:
        """Parse, chunk, embed, and index a resume."""
        if not resume.file_path:
            raise ParsingError("Resume file path missing")

        file_path = Path(resume.file_path)
        if not file_path.exists():
            raise ParsingError(f"Resume file not found on disk: {resume.file_path}")

        file_type = (resume.file_type or file_path.suffix.replace(".", "")).lower()

        parsed = await self.parsing_service.parse_file(str(file_path), file_type)
        sections_map = self._sections_to_dict(parsed.sections)
        if not sections_map:
            sections_map = {"full": parsed.cleaned_text}

        chunks = self.chunker.chunk_resume(resume.id, parsed.cleaned_text, sections_map)

        # Fallback: if semantic chunking yields nothing, create a single full-text chunk
        if not chunks:
            logger.warning("Chunker returned no chunks; using fallback full-text chunk")
            full_text = parsed.cleaned_text.strip()
            if not full_text:
                raise ParsingError("Failed to derive resume chunks (empty text)")
            chunks = [
                ResumeChunk(
                    resume_id=resume.id,
                    chunk_type="full_text",
                    content=full_text,
                    confidence_weight=0.8,
                    metadata={"source": "fallback", "note": "semantic chunking yielded zero chunks"},
                )
            ]

        embeddings = await self.embedding_service.embed_batch([chunk.content for chunk in chunks])
        for chunk, embedding in zip(chunks, embeddings):
            chunk.embedding = embedding

        if force_reindex:
            await self.chunk_repo.delete_chunks_by_resume_id(resume.id)
            await self.vector_store.delete_by_resume_id(resume.id)

        stored_chunks = await self.chunk_repo.create_chunks_batch(chunks)

        await self.vector_store.initialize()
        payload = [
            {
                "id": chunk.id,
                "vector": chunk.embedding,
                "metadata": {
                    "resume_id": chunk.resume_id,
                    "chunk_type": chunk.chunk_type,
                    "role": chunk.role,
                    "company": chunk.company,
                    "content": chunk.content,
                    "confidence_weight": chunk.confidence_weight,
                },
            }
            for chunk in stored_chunks
            if chunk.embedding
        ]

        if payload:
            await self.vector_store.upsert_embeddings(payload)

        logger.info(
            "Indexed resume %s with %s chunks (%s embeddings)",
            resume.id,
            len(stored_chunks),
            len(payload),
        )

        return {
            "chunks_created": len(stored_chunks),
            "embeddings_upserted": len(payload),
            "parsed_text": parsed.cleaned_text,
        }

    @staticmethod
    def _sections_to_dict(sections: list[ParsedSection]) -> dict[str, str]:
        section_map: dict[str, str] = {}
        for section in sections:
            content = section.content.strip()
            if not content:
                continue
            if section.section_type in section_map:
                section_map[section.section_type] += f"\n{content}"
            else:
                section_map[section.section_type] = content
        return section_map
