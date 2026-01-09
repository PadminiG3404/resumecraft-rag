"""
Vector store abstraction layer for embeddings and semantic search.
"""
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class SearchResult:
    """Result from vector search."""
    chunk_id: str
    content: str
    similarity_score: float
    metadata: dict
    embedding: Optional[list[float]] = None


class BaseVectorStore(ABC):
    """Abstract base class for vector stores."""
    
    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the vector store."""
        pass
    
    @abstractmethod
    async def upsert_embeddings(self, embeddings: list[dict]) -> None:
        """
        Upsert embeddings into vector store.
        
        Args:
            embeddings: List of dicts with id, vector, metadata
        """
        pass
    
    @abstractmethod
    async def search(
        self,
        query_vector: list[float],
        k: int = 5,
        filters: Optional[dict] = None,
    ) -> list[SearchResult]:
        """
        Search for similar embeddings.
        
        Args:
            query_vector: Query embedding vector
            k: Number of results
            filters: Optional metadata filters
            
        Returns:
            list[SearchResult]: Search results
        """
        pass
    
    @abstractmethod
    async def delete_by_resume_id(self, resume_id: str) -> None:
        """Delete embeddings for a resume."""
        pass
    
    @abstractmethod
    async def close(self) -> None:
        """Close connections."""
        pass


class FAISSVectorStore(BaseVectorStore):
    """
    FAISS (Facebook AI Similarity Search) vector store.
    Local, in-memory vector store for development/testing.
    """
    
    def __init__(self, dimension: int = 1536):
        try:
            import faiss
            self.faiss = faiss
        except ImportError:
            raise ImportError("faiss-cpu not installed. Install with: pip install faiss-cpu")
        
        self.dimension = dimension
        self.index = None
        self.id_map = {}  # Maps index position to chunk_id
        self.metadata_store = {}  # Maps chunk_id to metadata
        self.counter = 0
    
    async def initialize(self) -> None:
        """Initialize FAISS index."""
        self.index = self.faiss.IndexFlatL2(self.dimension)
        logger.info("FAISS index initialized")
    
    async def upsert_embeddings(self, embeddings: list[dict]) -> None:
        """
        Upsert embeddings into FAISS.
        
        Args:
            embeddings: List of {"id": str, "vector": list, "metadata": dict}
        """
        if not self.index:
            await self.initialize()
        
        import numpy as np
        
        vectors = np.array([e["vector"] for e in embeddings], dtype=np.float32)
        
        # Add to index
        self.index.add(vectors)
        
        # Map indices to IDs
        for i, embedding in enumerate(embeddings):
            idx = self.counter + i
            self.id_map[idx] = embedding["id"]
            self.metadata_store[embedding["id"]] = embedding.get("metadata", {})
        
        self.counter += len(embeddings)
        logger.info(f"Upserted {len(embeddings)} embeddings to FAISS")
    
    async def search(
        self,
        query_vector: list[float],
        k: int = 5,
        filters: Optional[dict] = None,
    ) -> list[SearchResult]:
        """Search FAISS index."""
        if not self.index:
            return []
        
        import numpy as np
        
        query = np.array([query_vector], dtype=np.float32)
        distances, indices = self.index.search(query, min(k, self.index.ntotal))
        
        results = []
        for distance, idx in zip(distances[0], indices):
            if idx == -1:  # Invalid result
                continue
            
            chunk_id = self.id_map.get(idx)
            if not chunk_id:
                continue
            
            metadata = self.metadata_store.get(chunk_id, {})
            
            # Apply filters
            if filters:
                if "resume_id" in filters and metadata.get("resume_id") != filters["resume_id"]:
                    continue
            
            # Convert L2 distance to similarity (0-1)
            similarity = 1.0 / (1.0 + float(distance))
            
            results.append(SearchResult(
                chunk_id=chunk_id,
                content=metadata.get("content", ""),
                similarity_score=similarity,
                metadata=metadata,
            ))
        
        return results
    
    async def delete_by_resume_id(self, resume_id: str) -> None:
        """Delete embeddings for a resume."""
        # FAISS doesn't support deletion, so we mark metadata as deleted
        to_delete = [
            cid for cid, meta in self.metadata_store.items()
            if meta.get("resume_id") == resume_id
        ]
        
        for chunk_id in to_delete:
            del self.metadata_store[chunk_id]
        
        logger.info(f"Deleted {len(to_delete)} embeddings for resume {resume_id}")
    
    async def close(self) -> None:
        """Close vector store."""
        self.index = None
        self.id_map.clear()
        self.metadata_store.clear()
        logger.info("FAISS vector store closed")


class AzureSearchVectorStore(BaseVectorStore):
    """
    Azure Cognitive Search vector store.
    Production-ready vector store for Azure deployments.
    """
    
    def __init__(
        self,
        endpoint: str,
        api_key: str,
        index_name: str = "resume-chunks",
        api_version: str = "2024-05-01-preview",
    ):
        try:
            from azure.search.documents import SearchClient  # type: ignore
            from azure.search.documents.indexes import SearchIndexClient  # type: ignore
            from azure.core.credentials import AzureKeyCredential  # type: ignore
            
            self.SearchClient = SearchClient
            self.SearchIndexClient = SearchIndexClient
            self.AzureKeyCredential = AzureKeyCredential
        except ImportError:
            raise ImportError("azure-search-documents not installed. Install with: pip install azure-search-documents")
        
        self.endpoint = endpoint
        self.api_key = api_key
        self.index_name = index_name
        self.api_version = api_version
        self.index_client = None
        self.search_client = None
    
    async def initialize(self) -> None:
        """Initialize Azure Search connection."""
        credential = self.AzureKeyCredential(self.api_key)
        self.index_client = self.SearchIndexClient(
            endpoint=self.endpoint,
            credential=credential
        )
        self.search_client = self.SearchClient(
            endpoint=self.endpoint,
            index_name=self.index_name,
            credential=credential
        )
        logger.info("Azure Search vector store initialized")
    
    async def upsert_embeddings(self, embeddings: list[dict]) -> None:
        """
        Upsert embeddings into Azure Search.
        
        Args:
            embeddings: List of {"id": str, "vector": list, "metadata": dict}
        """
        if not self.search_client:
            await self.initialize()
        
        documents = []
        for embedding in embeddings:
            doc = {
                "id": embedding["id"],
                "content_vector": embedding["vector"],
                **embedding.get("metadata", {})
            }
            documents.append(doc)
        
        # Batch upsert
        results = self.search_client.upload_documents(documents)
        logger.info(f"Upserted {len(results)} documents to Azure Search")
    
    async def search(
        self,
        query_vector: list[float],
        k: int = 5,
        filters: Optional[dict] = None,
    ) -> list[SearchResult]:
        """Search Azure Search index."""
        if not self.search_client:
            await self.initialize()
        
        # Build filter
        filter_expr = None
        if filters and "resume_id" in filters:
            filter_expr = f"resume_id eq '{filters['resume_id']}'"
        
        results = self.search_client.search(
            search_text=None,
            vector_queries=[
                {
                    "kind": "vector",
                    "vector": query_vector,
                    "k": k,
                    "fields": "content_vector",
                }
            ],
            filter=filter_expr,
            top=k,
            select=["id", "content", "resume_id", "chunk_type", "@search.score"],
        )
        
        search_results = []
        for result in results:
            search_results.append(SearchResult(
                chunk_id=result["id"],
                content=result.get("content", ""),
                similarity_score=result.get("@search.score", 0.0),
                metadata={
                    "resume_id": result.get("resume_id"),
                    "chunk_type": result.get("chunk_type"),
                },
            ))
        
        return search_results
    
    async def delete_by_resume_id(self, resume_id: str) -> None:
        """Delete embeddings for a resume."""
        if not self.search_client:
            await self.initialize()
        
        # Search for all documents with this resume_id
        results = self.search_client.search(
            search_text="*",
            filter=f"resume_id eq '{resume_id}'",
            select=["id"],
        )
        
        # Extract IDs and delete
        ids_to_delete = [result["id"] for result in results]
        
        if ids_to_delete:
            delete_docs = [{"id": id_} for id_ in ids_to_delete]
            self.search_client.delete_documents(delete_docs)
            logger.info(f"Deleted {len(ids_to_delete)} documents for resume {resume_id}")
    
    async def close(self) -> None:
        """Close Azure Search connection."""
        self.search_client = None
        logger.info("Azure Search vector store closed")


class InMemoryVectorStore(BaseVectorStore):
    """Simple in-memory vector store for local development and testing."""

    def __init__(self, dimension: int = 512):
        self.dimension = dimension
        self.vectors: dict[str, list[float]] = {}
        self.metadata_store: dict[str, dict] = {}

    async def initialize(self) -> None:
        return None

    async def upsert_embeddings(self, embeddings: list[dict]) -> None:
        for embedding in embeddings:
            vector = embedding["vector"]
            if not vector:
                continue
            self.vectors[embedding["id"]] = vector
            self.metadata_store[embedding["id"]] = embedding.get("metadata", {})

    async def search(
        self,
        query_vector: list[float],
        k: int = 5,
        filters: Optional[dict] = None,
    ) -> list[SearchResult]:
        results = []
        for chunk_id, vector in self.vectors.items():
            metadata = self.metadata_store.get(chunk_id, {})
            if filters and "resume_id" in filters:
                if metadata.get("resume_id") != filters["resume_id"]:
                    continue
            score = self._cosine_similarity(query_vector, vector)
            results.append(SearchResult(
                chunk_id=chunk_id,
                content=metadata.get("content", ""),
                similarity_score=score,
                metadata=metadata,
            ))

        results.sort(key=lambda r: r.similarity_score, reverse=True)
        return results[:k]

    async def delete_by_resume_id(self, resume_id: str) -> None:
        to_delete = [cid for cid, meta in self.metadata_store.items() if meta.get("resume_id") == resume_id]
        for chunk_id in to_delete:
            self.metadata_store.pop(chunk_id, None)
            self.vectors.pop(chunk_id, None)

    async def close(self) -> None:
        self.vectors.clear()
        self.metadata_store.clear()

    def _cosine_similarity(self, a: list[float], b: list[float]) -> float:
        size = min(len(a), len(b))
        if size == 0:
            return 0.0
        dot = sum(a[i] * b[i] for i in range(size))
        norm_a = math.sqrt(sum(a[i] * a[i] for i in range(size)))
        norm_b = math.sqrt(sum(b[i] * b[i] for i in range(size)))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)


class VectorStoreFactory:
    """Factory for creating vector store instances."""
    
    @staticmethod
    def create(
        store_type: str = "faiss",
        **kwargs
    ) -> BaseVectorStore:
        """
        Create a vector store instance.
        
        Args:
            store_type: Type of vector store (faiss or azure)
            **kwargs: Configuration for the store
            
        Returns:
            BaseVectorStore: Vector store instance
        """
        if store_type.lower() == "faiss":
            dimension = kwargs.get("dimension", 1536)
            try:
                return FAISSVectorStore(dimension=dimension)
            except ImportError as exc:
                logger.warning(
                    "FAISS not available (%s). Falling back to in-memory vector store.",
                    exc,
                )
                return InMemoryVectorStore(dimension=dimension)
        
        elif store_type.lower() == "azure":
            endpoint = kwargs.get("endpoint")
            api_key = kwargs.get("api_key")
            index_name = kwargs.get("index_name", "resume-chunks")
            
            if not endpoint or not api_key:
                raise ValueError("Azure Search requires endpoint and api_key")
            
            return AzureSearchVectorStore(
                endpoint=endpoint,
                api_key=api_key,
                index_name=index_name,
            )
        
        elif store_type.lower() == "memory":
            dimension = kwargs.get("dimension", 512)
            return InMemoryVectorStore(dimension=dimension)

        else:
            raise ValueError(f"Unsupported vector store type: {store_type}")
