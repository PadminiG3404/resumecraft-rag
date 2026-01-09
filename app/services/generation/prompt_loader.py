"""
Prompt registry and loader for versioned prompt management.
"""
from pathlib import Path
from typing import Optional
from functools import lru_cache

from app.core.config import settings
from app.core.errors import ConfigurationError
from app.core.logging import get_logger

logger = get_logger(__name__)


class PromptLoader:
    """
    Loader for versioned prompt templates.
    """
    
    def __init__(self, version: str = "v1"):
        self.version = version
        self.base_path = Path(settings.PROMPT_STORAGE_PATH) / version
        
        if not self.base_path.exists():
            logger.warning(f"Prompt directory not found: {self.base_path}")
    
    def load(self, prompt_name: str) -> str:
        """
        Load a prompt template by name.
        
        Args:
            prompt_name: Name of the prompt (without extension)
            
        Returns:
            str: Prompt template content
            
        Raises:
            ConfigurationError: If prompt file not found
        """
        prompt_path = self.base_path / f"{prompt_name}.md"
        
        if not prompt_path.exists():
            raise ConfigurationError(
                f"Prompt not found: {prompt_name}",
                {"version": self.version, "path": str(prompt_path)}
            )
        
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            logger.info(f"Loaded prompt: {prompt_name} (v{self.version})")
            return content
            
        except Exception as e:
            raise ConfigurationError(
                f"Failed to load prompt: {prompt_name}",
                {"error": str(e)}
            )
    
    def format(self, prompt_name: str, **kwargs) -> str:
        """
        Load and format a prompt template with variables.
        
        Args:
            prompt_name: Name of the prompt
            **kwargs: Variables to format into the prompt
            
        Returns:
            str: Formatted prompt
        """
        template = self.load(prompt_name)
        
        try:
            formatted = template.format(**kwargs)
            return formatted
        except KeyError as e:
            raise ConfigurationError(
                f"Missing variable in prompt formatting: {e}",
                {"prompt": prompt_name, "variables": list(kwargs.keys())}
            )
    
    def list_prompts(self) -> list[str]:
        """
        List all available prompts for this version.
        
        Returns:
            list[str]: List of prompt names
        """
        if not self.base_path.exists():
            return []
        
        prompts = [
            p.stem for p in self.base_path.glob("*.md")
        ]
        
        return sorted(prompts)


class PromptRegistry:
    """
    Central registry for all prompts with caching.
    """
    
    _instance: Optional["PromptRegistry"] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if not hasattr(self, "_initialized"):
            self._loaders: dict[str, PromptLoader] = {}
            self._initialized = True
            logger.info("Prompt registry initialized")
    
    def get_loader(self, version: str = "v1") -> PromptLoader:
        """
        Get a prompt loader for a specific version.
        
        Args:
            version: Prompt version
            
        Returns:
            PromptLoader: Loader instance
        """
        if version not in self._loaders:
            self._loaders[version] = PromptLoader(version)
        
        return self._loaders[version]
    
    def load_prompt(self, prompt_name: str, version: str = "v1") -> str:
        """
        Load a prompt by name and version.
        
        Args:
            prompt_name: Prompt name
            version: Prompt version
            
        Returns:
            str: Prompt content
        """
        loader = self.get_loader(version)
        return loader.load(prompt_name)
    
    def format_prompt(self, prompt_name: str, version: str = "v1", **kwargs) -> str:
        """
        Load and format a prompt.
        
        Args:
            prompt_name: Prompt name
            version: Prompt version
            **kwargs: Template variables
            
        Returns:
            str: Formatted prompt
        """
        loader = self.get_loader(version)
        return loader.format(prompt_name, **kwargs)


# Global registry instance
prompt_registry = PromptRegistry()
