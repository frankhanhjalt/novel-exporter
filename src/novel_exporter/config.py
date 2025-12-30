"""Configuration management for Novel Exporter."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Get project root directory (where pyproject.toml is)
PROJECT_ROOT = Path(__file__).parent.parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="NOVEL_",
        extra="ignore",
    )

    # OpenRouter API settings (for Grok)
    openrouter_api_key: str = Field(default="", description="OpenRouter API key")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        description="OpenRouter API base URL",
    )
    translation_model: str = Field(
        default="x-ai/grok-4.1-fast",
        description="Model to use for translation",
    )
    fallback_model: str = Field(
        default="x-ai/grok-4.1-fast",
        description="Fallback model when primary model blocks content",
    )

    # Qwen TTS settings
    dashscope_api_key: str = Field(default="", description="DashScope API key for Qwen TTS")
    dashscope_base_url: str = Field(
        default="https://dashscope-intl.aliyuncs.com/api/v1",
        description="DashScope API base URL",
    )
    tts_model: str = Field(
        default="qwen3-tts-flash",
        description="Qwen TTS model to use",
    )
    tts_voice: str = Field(
        default="Cherry",
        description="Default TTS voice",
    )

    # Processing settings
    batch_size: int = Field(default=5, description="Number of chapters to process in parallel")
    max_retries: int = Field(default=3, description="Maximum retries for API calls")
    chunk_size: int = Field(default=2000, description="Maximum characters per translation chunk")
    tts_chunk_size: int = Field(default=500, description="Maximum characters per TTS chunk")

    # Output settings
    output_dir: Path = Field(default=DEFAULT_OUTPUT_DIR, description="Output directory")
    input_dir: Path = Field(default=PROJECT_ROOT / "input", description="Input directory")
    url_dir: Path = Field(default=PROJECT_ROOT / "url", description="URL lists directory")

    # Translation settings
    source_language: Literal["english", "japanese", "auto"] = Field(
        default="auto",
        description="Source language for translation",
    )
    target_language: str = Field(default="chinese", description="Target language")

    def validate_api_keys(self) -> list[str]:
        """Validate that required API keys are set."""
        errors = []
        if not self.openrouter_api_key:
            errors.append("NOVEL_OPENROUTER_API_KEY is not set")
        if not self.dashscope_api_key:
            errors.append("NOVEL_DASHSCOPE_API_KEY is not set")
        return errors


# Global settings instance
settings = Settings()
