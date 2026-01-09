"""
Gemini client implementation using native Google Generative AI SDK.
"""
import json
import re
from typing import Any, Optional

import google.generativeai as genai

from app.core.config import settings
from app.core.errors import LLMError
from app.core.logging import get_logger
from app.infra.llm.base import BaseLLMClient

logger = get_logger(__name__)


class GeminiClient(BaseLLMClient):
    """
    Google Gemini client for LLM operations.
    """
    
    def __init__(self):
        if not settings.OPENAI_API_KEY:
            raise LLMError("OPENAI_API_KEY not configured")
        
        # Configure Gemini with API key
        genai.configure(api_key=settings.OPENAI_API_KEY)
        
        self.default_model = settings.DEFAULT_MODEL
        logger.info(f"Gemini client initialized with model: {self.default_model}")
    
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
        Generate completion from Gemini.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            response_format: Optional response format (ignored for Gemini)
            model: Optional model override
            
        Returns:
            str: Generated completion
        """
        try:
            model_name = model or self.default_model
            
            # Create model instance
            gemini_model = genai.GenerativeModel(
                model_name=model_name,
                generation_config={
                    "temperature": temperature,
                    "max_output_tokens": max_tokens,
                }
            )
            
            # Combine system prompt and user prompt
            full_prompt = prompt
            if system_prompt:
                full_prompt = f"{system_prompt}\n\n{prompt}"
            
            # Generate content
            response = gemini_model.generate_content(full_prompt)
            
            content = response.text
            
            if not content:
                raise LLMError("Empty response from Gemini")
            
            logger.info(f"Generated {len(content)} characters")
            return content
            
        except Exception as e:
            logger.error(f"Gemini generation error: {e}")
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
        Generate JSON response from Gemini.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            model: Optional model override
            
        Returns:
            dict: Parsed JSON response
        """
        try:
            model_name = model or self.default_model
            
            # Don't use JSON mode - generate as text and parse manually
            # (JSON mode has issues with incomplete responses on Gemini 2.5)
            gemini_model = genai.GenerativeModel(
                model_name=model_name,
                generation_config={
                    "temperature": temperature,
                    "max_output_tokens": max_tokens,
                }
            )
            
            # Combine system prompt and user prompt
            full_prompt = prompt
            if system_prompt:
                full_prompt = f"{system_prompt}\n\n{prompt}"
            
            # Generate content
            response = gemini_model.generate_content(full_prompt)
            content = response.text.strip()
            
            if not content:
                raise LLMError("Empty response from Gemini")
            
            try:
                # Clean up response if it contains markdown code blocks
                if content.startswith("```json"):
                    content = content[7:]
                elif content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()
                
                # Try to fix common JSON issues before parsing
                # Remove trailing commas before closing braces/brackets
                content = re.sub(r',(\s*[}\]])', r'\1', content)
                
                result = json.loads(content)
                logger.info("Successfully parsed JSON response")
                logger.info(f"Response keys: {list(result.keys())}")
                return result
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON: {e}")
                logger.error(f"Raw content first 800 chars: {content[:800]}")
                
                # Try to salvage by extracting fields from incomplete JSON
                try:
                    result = {}
                    
                    # Extract summary/content field
                    summary_match = re.search(r'"summary"\s*:\s*"([^"]*(?:\\"[^"]*)*)"', content)
                    if not summary_match:
                        summary_match = re.search(r'"summary"\s*:\s*"([^"]+)', content)
                    if summary_match:
                        result['summary'] = summary_match.group(1).replace('\\"', '"')
                        logger.info("Extracted summary from incomplete JSON")
                    
                    # Extract confidence
                    conf_match = re.search(r'"confidence"\s*:\s*"([^"]+)"', content)
                    if conf_match:
                        result['confidence'] = conf_match.group(1)
                    else:
                        result['confidence'] = 'medium'
                    
                    # Extract role (for job analysis)
                    role_match = re.search(r'"role"\s*:\s*"([^"]+)"', content)
                    if role_match:
                        result['role'] = role_match.group(1)
                        logger.info("Extracted role from incomplete JSON")
                    
                    # Extract arrays (skills, technologies, etc.)
                    for field in ['hard_skills', 'soft_skills', 'tools', 'technologies', 
                                  'must_have', 'nice_to_have', 'education_requirements', 
                                  'certifications', 'responsibilities']:
                        array_match = re.search(rf'"{field}"\s*:\s*\[(.*?)\]', content, re.DOTALL)
                        if array_match:
                            items_str = array_match.group(1)
                            # Extract quoted strings
                            items = re.findall(r'"([^"]+)"', items_str)
                            result[field] = items
                            logger.info(f"Extracted {field}: {len(items)} items")
                        else:
                            result[field] = []
                    
                    # Extract numeric fields
                    yoe_match = re.search(r'"years_of_experience"\s*:\s*(\d+)', content)
                    if yoe_match:
                        result['years_of_experience'] = int(yoe_match.group(1))
                    
                    # Extract string fields
                    for field in ['seniority_level', 'industry']:
                        field_match = re.search(rf'"{field}"\s*:\s*"([^"]*)"', content)
                        if field_match:
                            result[field] = field_match.group(1)
                    
                    # Add defaults for missing fields
                    if 'skill_categories' not in result:
                        result['skill_categories'] = []
                    if 'hallucination_check' not in result:
                        result['hallucination_check'] = {'risk_level': 'unknown'}
                    
                    if result.get('summary') or result.get('role'):
                        logger.info("Successfully recovered data from incomplete JSON response")
                        return result
                    
                except Exception as recovery_e:
                    logger.warning(f"Regex recovery failed: {recovery_e}")
                
                raise LLMError(f"Invalid JSON response: {str(e)}")
                
        except Exception as e:
            logger.error(f"Gemini JSON generation error: {e}")
            raise LLMError(f"Failed to generate JSON: {str(e)}")
    
    async def generate_embedding(
        self,
        text: str,
        model: Optional[str] = None,
    ) -> list[float]:
        """
        Generate embedding vector from text.
        
        Args:
            text: Text to embed
            model: Optional model override (e.g., 'models/embedding-001')
            
        Returns:
            list[float]: Embedding vector
        """
        try:
            embedding_model = model or "models/embedding-001"
            
            result = genai.embed_content(
                model=embedding_model,
                content=text,
                task_type="retrieval_document"
            )
            
            embedding = result['embedding']
            logger.info(f"Generated embedding of length {len(embedding)}")
            return embedding
            
        except Exception as e:
            logger.error(f"Embedding generation error: {e}")
            raise LLMError(f"Failed to generate embedding: {str(e)}")
