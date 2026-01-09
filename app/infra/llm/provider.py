"""
Model provider abstraction layer.
Allows easy switching between different LLM providers.
"""
from abc import ABC, abstractmethod
from enum import Enum
from typing import Optional, Any

from app.core.logging import get_logger

logger = get_logger(__name__)


class ModelProvider(str, Enum):
    """Supported model providers."""
    OPENAI = "openai"
    AZURE_OPENAI = "azure_openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"


class LLMProvider(ABC):
    """
    Abstract base class for LLM providers.
    
    All providers must implement this interface to be used
    in the generation pipeline.
    """
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the provider name."""
        pass
    
    @abstractmethod
    async def generate_text(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 1000,
        model: Optional[str] = None,
        **kwargs,
    ) -> str:
        """
        Generate text from prompt.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            model: Model name (provider-specific)
            **kwargs: Additional provider-specific parameters
            
        Returns:
            str: Generated text
        """
        pass
    
    @abstractmethod
    async def generate_json(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        model: Optional[str] = None,
        **kwargs,
    ) -> dict:
        """
        Generate structured JSON from prompt.
        
        Args:
            prompt: Input prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            model: Model name (provider-specific)
            **kwargs: Additional provider-specific parameters
            
        Returns:
            dict: Parsed JSON response
        """
        pass
    
    @abstractmethod
    async def embed_text(
        self,
        text: str,
        model: Optional[str] = None,
        **kwargs,
    ) -> list[float]:
        """
        Generate embeddings for text.
        
        Args:
            text: Input text
            model: Embedding model name
            **kwargs: Additional provider-specific parameters
            
        Returns:
            list[float]: Embedding vector
        """
        pass
    
    async def close(self):
        """Clean up resources."""
        pass


class ModelProviderFactory:
    """
    Factory for creating LLM provider instances.
    
    Centralizes provider instantiation and configuration.
    """
    
    @staticmethod
    def create(
        provider: ModelProvider = ModelProvider.OPENAI,
        **config
    ) -> "LLMProvider":
        """
        Create an LLM provider instance.
        
        Args:
            provider: Provider type
            **config: Provider-specific configuration
            
        Returns:
            LLMProvider: Provider instance
        """
        if provider == ModelProvider.OPENAI:
            from app.infra.llm.openai_client import OpenAIClient
            return OpenAIClient(**config)  # type: ignore
        
        elif provider == ModelProvider.AZURE_OPENAI:
            from app.infra.llm.azure_openai_client import AzureOpenAIClient
            return AzureOpenAIClient(**config)
        
        elif provider == ModelProvider.ANTHROPIC:
            from app.infra.llm.claude_client import ClaudeClient
            return ClaudeClient(**config)  # type: ignore
        
        elif provider == ModelProvider.GOOGLE:
            from app.infra.llm.gemini_client import GeminiClient
            return GeminiClient(**config)  # type: ignore
        
        else:
            raise ValueError(f"Unknown provider: {provider}")
    
    @staticmethod
    def create_from_config(config_dict: dict) -> LLMProvider:
        """
        Create provider from configuration dictionary.
        
        Args:
            config_dict: Configuration with 'provider' key
            
        Returns:
            LLMProvider: Provider instance
        """
        provider_name = config_dict.get("provider", "openai")
        provider = ModelProvider(provider_name)
        
        # Remove 'provider' from config before passing to create
        provider_config = {k: v for k, v in config_dict.items() if k != "provider"}
        
        return ModelProviderFactory.create(provider, **provider_config)
