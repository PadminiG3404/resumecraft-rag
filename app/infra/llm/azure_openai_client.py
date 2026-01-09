"""
Azure OpenAI client implementation.
"""
import json
import os
from typing import Optional

from openai import AzureOpenAI
from app.core.config import settings
from app.core.logging import get_logger
from app.infra.llm.provider import LLMProvider

logger = get_logger(__name__)


class AzureOpenAIClient(LLMProvider):
    """
    Azure OpenAI API client.
    
    Supports GPT-4, GPT-4o, and embedding models via Azure.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        endpoint: Optional[str] = None,
        api_version: str = "2024-02-15-preview",
        deployment_name: Optional[str] = None,
        embedding_deployment: Optional[str] = None,
    ):
        """
        Initialize Azure OpenAI client.
        
        Args:
            api_key: Azure OpenAI API key
            endpoint: Azure OpenAI endpoint URL
            api_version: API version
            deployment_name: Default deployment name for completions
            embedding_deployment: Deployment name for embeddings
        """
        self.api_key = api_key or os.getenv("AZURE_OPENAI_API_KEY")
        self.endpoint = endpoint or os.getenv("AZURE_OPENAI_ENDPOINT")
        self.api_version = api_version
        self.deployment_name = deployment_name or os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")
        self.embedding_deployment = embedding_deployment or os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-large")
        
        if not self.api_key or not self.endpoint:
            raise ValueError("Azure OpenAI API key and endpoint are required")
        
        self.client = AzureOpenAI(
            api_key=self.api_key,
            api_version=self.api_version,
            azure_endpoint=self.endpoint,
        )
        
        logger.info(f"Initialized Azure OpenAI client: endpoint={self.endpoint}")
    
    @property
    def provider_name(self) -> str:
        """Return provider name."""
        return "azure_openai"
    
    async def generate_text(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        model: Optional[str] = None,
        **kwargs,
    ) -> str:
        """
        Generate text using Azure OpenAI.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens
            model: Deployment name (overrides default)
            **kwargs: Additional parameters
            
        Returns:
            str: Generated text
        """
        deployment = model or self.deployment_name
        
        try:
            response = self.client.chat.completions.create(
                model=deployment,
                messages=[
                    {"role": "system", "content": "You are a professional resume writer."},
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs
            )
            
            return response.choices[0].message.content
        
        except Exception as e:
            logger.error(f"Azure OpenAI generation error: {e}")
            raise
    
    async def generate_json(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        model: Optional[str] = None,
        **kwargs,
    ) -> dict:
        """
        Generate structured JSON using Azure OpenAI.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens
            model: Deployment name (overrides default)
            **kwargs: Additional parameters
            
        Returns:
            dict: Parsed JSON
        """
        deployment = model or self.deployment_name
        
        try:
            response = self.client.chat.completions.create(
                model=deployment,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that outputs valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
                **kwargs
            )
            
            content = response.choices[0].message.content
            return json.loads(content)
        
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON: {e}")
            return {"error": "Invalid JSON response"}
        except Exception as e:
            logger.error(f"Azure OpenAI JSON generation error: {e}")
            raise
    
    async def embed_text(
        self,
        text: str,
        model: Optional[str] = None,
        **kwargs,
    ) -> list[float]:
        """
        Generate embeddings using Azure OpenAI.
        
        Args:
            text: Input text
            model: Embedding deployment name
            **kwargs: Additional parameters
            
        Returns:
            list[float]: Embedding vector
        """
        deployment = model or self.embedding_deployment
        
        try:
            response = self.client.embeddings.create(
                model=deployment,
                input=text,
                **kwargs
            )
            
            return response.data[0].embedding
        
        except Exception as e:
            logger.error(f"Azure OpenAI embedding error: {e}")
            raise
