"""
Claude (Anthropic) client implementation using the Anthropic SDK.
"""
import json
import re
from typing import Any, Optional

from anthropic import AsyncAnthropic

from app.core.config import settings
from app.core.errors import LLMError
from app.core.logging import get_logger
from app.infra.llm.base import BaseLLMClient

logger = get_logger(__name__)


class ClaudeClient(BaseLLMClient):
    """
    Anthropic Claude client for LLM operations.
    """
    
    def __init__(self):
        if not settings.OPENAI_API_KEY:
            raise LLMError("OPENAI_API_KEY (Anthropic API key) not configured")
        
        # Initialize Anthropic client
        self.client = AsyncAnthropic(api_key=settings.OPENAI_API_KEY)
        self.default_model = settings.DEFAULT_MODEL
        logger.info(f"Claude client initialized with model: {self.default_model}")
    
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
        Generate completion from Claude.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            response_format: Not used for Claude
            model: Optional model override
            
        Returns:
            str: Generated text
        """
        try:
            model_name = model or self.default_model
            
            # Build messages
            messages = [{"role": "user", "content": prompt}]
            
            # Build system parameter - Claude requires list or string, but not None
            system_param = system_prompt if system_prompt else None
            
            # Create message with Claude API
            kwargs = {
                "model": model_name,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": messages
            }
            
            # Only add system if it's not None
            if system_param:
                kwargs["system"] = system_param
            
            response = await self.client.messages.create(**kwargs)
            
            content = response.content[0].text
            
            if not content:
                raise LLMError("Empty response from Claude")
            
            logger.info(f"Generated {len(content)} characters")
            return content
            
        except Exception as e:
            logger.error(f"Claude generation error: {e}")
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
        Generate JSON response from Claude.
        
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
            # Generate text response
            content = await self.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                model=model,
            )
            
            content = content.strip()
            
            if not content:
                logger.error("Empty response from Claude")
                raise LLMError("Empty response from Claude")
            
            logger.info(f"Claude response length: {len(content)} chars")
            logger.info(f"Claude response preview: {content[:200]}")
            
            try:
                # Clean up response if it contains markdown code blocks
                if content.startswith("```json"):
                    content = content[7:]
                elif content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()
                
                # Extract JSON from text if Claude added explanatory text
                # Look for first { or [ character
                json_start = min((content.find('{'), content.find('[')))
                if json_start == -1:
                    # One of them might be -1, try again
                    json_start = max((content.find('{'), content.find('[')))
                
                if json_start > 0:
                    logger.info(f"Found JSON starting at position {json_start}, removing prefix text")
                    logger.info(f"Removed prefix: {content[:json_start]}")
                    content = content[json_start:]
                elif json_start == -1:
                    logger.error("No JSON object or array found in response")
                    logger.error(f"Content: {content[:500]}")
                
                # Try to fix common JSON issues before parsing
                # Remove trailing commas before closing braces/brackets
                content = re.sub(r',(\s*[}\]])', r'\1', content)
                
                logger.info(f"Final JSON to parse (first 300 chars): {content[:300]}")
                decoder = json.JSONDecoder()
                result, end_index = decoder.raw_decode(content)
                leftover = content[end_index:].strip()
                if leftover:
                    logger.info(
                        "Ignoring trailing text after JSON response (length=%s)",
                        len(leftover),
                    )
                
                logger.info("Successfully parsed JSON response")
                logger.info(f"Response keys: {list(result.keys())}")
                return result
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON: {e}")
                logger.error(f"Raw content length: {len(content)}")
                logger.error(f"Raw content first 1000 chars: {content[:1000]}")
                logger.error(f"Raw content last 500 chars: {content[-500:]}")
                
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
            logger.error(f"Claude JSON generation error: {e}")
            raise LLMError(f"Failed to generate JSON: {str(e)}")
    
    async def generate_embedding(
        self,
        text: str,
        model: Optional[str] = None,
    ) -> list[float]:
        """
        Generate text embedding.
        
        Note: Claude doesn't provide embeddings natively.
        This would require a separate embedding service.
        
        Args:
            text: Text to embed
            model: Optional model override
            
        Returns:
            list[float]: Embedding vector
        """
        raise NotImplementedError(
            "Claude does not provide embeddings. "
            "Use OpenAI embeddings or Voyage AI for embeddings."
        )
