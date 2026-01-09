"""
OpenAI/Gemini client implementation.
Supports both Azure OpenAI and Google Gemini APIs.
"""
import json
from typing import Any, Optional

from openai import AsyncOpenAI, AsyncAzureOpenAI

from app.core.config import settings
from app.core.errors import LLMError
from app.core.logging import get_logger
from app.infra.llm.base import BaseLLMClient

logger = get_logger(__name__)


class OpenAIClient(BaseLLMClient):
    """
    OpenAI/Gemini client for LLM operations.
    Automatically detects API type and delegates to appropriate client.
    """
    
    def __init__(self):
        if not settings.OPENAI_API_KEY:
            raise LLMError("OPENAI_API_KEY not configured")
        
        # Detect API type based on base URL
        is_claude = "anthropic" in settings.OPENAI_API_BASE.lower() or "claude" in settings.OPENAI_API_BASE.lower()
        is_gemini = "generativelanguage.googleapis.com" in settings.OPENAI_API_BASE.lower()
        
        if is_claude:
            # Use native Claude/Anthropic client
            from app.infra.llm.claude_client import ClaudeClient
            self._delegate = ClaudeClient()
            logger.info("Using Claude client")
        elif is_gemini:
            # Use native Gemini client
            from app.infra.llm.gemini_client import GeminiClient
            self._delegate = GeminiClient()
            logger.info("Using Gemini client")
        elif "azure.com" in settings.OPENAI_API_BASE.lower():
            # Azure OpenAI
            self.client = AsyncAzureOpenAI(
                api_key=settings.OPENAI_API_KEY,
                api_version=settings.OPENAI_API_VERSION,
                azure_endpoint=settings.OPENAI_API_BASE,
            )
            self._delegate = None
            logger.info("Azure OpenAI client initialized")
        else:
            # Standard OpenAI
            self.client = AsyncOpenAI(
                api_key=settings.OPENAI_API_KEY,
                base_url=settings.OPENAI_API_BASE,
            )
            self._delegate = None
            logger.info("OpenAI client initialized")
        
        self.default_model = settings.DEFAULT_MODEL
        logger.info(f"Default model: {self.default_model}")
    
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2000,
        response_format: Optional[dict[str, Any]] = None,
        model: Optional[str] = None,
    ) -> str:
        """
        Generate completion from LLM.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            response_format: Optional response format specification
            model: Optional model override
            
        Returns:
            str: Generated completion
        """
        # Delegate to Gemini client if configured
        if self._delegate:
            return await self._delegate.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                model=model,
            )
        
        # OpenAI/Azure OpenAI implementation
        messages = []
        
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        
        messages.append({"role": "user", "content": prompt})
        
        try:
            kwargs = {
                "model": model or self.default_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            
            if response_format:
                kwargs["response_format"] = response_format
            
            response = await self.client.chat.completions.create(**kwargs)
            
            content = response.choices[0].message.content
            
            if not content:
                raise LLMError("Empty response from LLM")
            
            logger.info(f"Generated {len(content)} characters")
            return content
            
        except Exception as e:
            logger.error(f"LLM generation error: {e}")
            raise LLMError(f"Failed to generate completion: {str(e)}")
    
    async def generate_json(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2000,
        model: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Generate JSON response from LLM.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            model: Optional model override
            
        Returns:
            dict: Parsed JSON response
        """
        # Delegate to Gemini client if configured
        if self._delegate:
            return await self._delegate.generate_json(
                prompt=prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                model=model,
            )
        
        # OpenAI/Azure implementation with response_format
        response_format = {"type": "json_object"}
        
        # Ensure prompt mentions JSON
        if "json" not in prompt.lower():
            prompt = f"{prompt}\n\nRespond with valid JSON only."
        
        content = await self.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
            model=model,
        )
        
        try:
            result = json.loads(content)
            logger.info("Successfully parsed JSON response")
            return result
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON: {e}")
            logger.error(f"Raw content: {content}")
            raise LLMError(f"Invalid JSON response: {str(e)}")
    
    async def generate_embedding(
        self,
        text: str,
        model: Optional[str] = None,
    ) -> list[float]:
        """
        Generate embedding vector from text.
        
        Args:
            text: Text to embed
            model: Optional model override
            
        Returns:
            list[float]: Embedding vector
        """
        # Delegate to Gemini client if configured
        if self._delegate:
            return await self._delegate.generate_embedding(text=text, model=model)
        
        # OpenAI/Azure implementation
        try:
            embedding_model = model or settings.EMBEDDING_DEPLOYMENT
            
            response = await self.client.embeddings.create(
                model=embedding_model,
                input=text,
            )
            
            embedding = response.data[0].embedding
            logger.info(f"Generated embedding of length {len(embedding)}")
            return embedding
            
        except Exception as e:
            logger.error(f"Embedding generation error: {e}")
            raise LLMError(f"Failed to generate embedding: {str(e)}")
