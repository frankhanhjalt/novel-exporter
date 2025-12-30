"""Batch processing pipeline for novel translation."""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from rich.console import Console
from rich.progress import Progress, TaskID

from ..config import settings
from ..formatters.novel_formatter import NovelFormatter
from ..formatters.tts_formatter import TTSFormatter
from ..parsers.base import Novel, Chapter
from ..parsers.txt_parser import TxtParser
from ..parsers.url_parser import URLParser
from ..tts.qwen_tts import QwenTTS, TTSConfig
from ..utils.file_utils import ensure_dir, safe_filename
from .translator import GrokTranslator, TranslationConfig


console = Console()


@dataclass
class PipelineConfig:
    """Configuration for the translation pipeline."""

    # Input/Output
    output_dir: Path = field(default_factory=lambda: Path("output"))

    # Translation settings
    translation_config: TranslationConfig = field(default_factory=TranslationConfig)

    # TTS settings
    tts_config: TTSConfig = field(default_factory=TTSConfig)
    generate_audio: bool = False

    # Processing settings
    batch_size: int = 3
    max_concurrent_translations: int = 2
    max_concurrent_tts: int = 2

    # Pixiv authentication
    pixiv_session: str | None = None

    # Progress callbacks
    on_progress: Callable[[str, int, int], None] | None = None


@dataclass
class PipelineResult:
    """Result of pipeline processing."""

    novel_title: str
    source_url: str | None
    output_dir: Path
    novel_format_path: Path | None = None
    tts_format_path: Path | None = None
    audio_paths: list[Path] = field(default_factory=list)
    chapters_processed: int = 0
    errors: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)


class TranslationPipeline:
    """Main pipeline for batch novel translation and TTS generation."""

    def __init__(self, config: PipelineConfig | None = None):
        """Initialize the pipeline.

        Args:
            config: Pipeline configuration
        """
        self.config = config or PipelineConfig()

        # Initialize components
        self.translator = GrokTranslator(config=self.config.translation_config)
        self.url_parser = URLParser(pixiv_session=self.config.pixiv_session)
        self.txt_parser = TxtParser()
        self.novel_formatter = NovelFormatter()
        self.tts_formatter = TTSFormatter()
        self.tts_client = QwenTTS(config=self.config.tts_config)

    async def process_url(self, url: str) -> PipelineResult:
        """Process a single URL through the full pipeline.

        Args:
            url: URL to process

        Returns:
            Pipeline result
        """
        result = PipelineResult(
            novel_title="",
            source_url=url,
            output_dir=self.config.output_dir,
        )

        try:
            # Fetch and parse
            console.print(f"[blue]Fetching:[/blue] {url}")
            novel = await self.url_parser.parse_async(url)
            result.novel_title = novel.title

            console.print(f"[green]Parsed:[/green] {novel.title} ({len(novel.chapters)} chapters)")

            # Process the novel
            result = await self._process_novel(novel, result)

        except Exception as e:
            result.errors.append(f"Failed to process URL: {str(e)}")
            console.print(f"[red]Error:[/red] {e}")

        return result

    async def process_file(self, file_path: Path) -> PipelineResult:
        """Process a local file through the pipeline.

        Args:
            file_path: Path to file

        Returns:
            Pipeline result
        """
        result = PipelineResult(
            novel_title="",
            source_url=None,
            output_dir=self.config.output_dir,
        )

        try:
            console.print(f"[blue]Reading:[/blue] {file_path}")
            novel = self.txt_parser.parse(file_path)
            result.novel_title = novel.title

            console.print(f"[green]Parsed:[/green] {novel.title} ({len(novel.chapters)} chapters)")

            result = await self._process_novel(novel, result)

        except Exception as e:
            result.errors.append(f"Failed to process file: {str(e)}")
            console.print(f"[red]Error:[/red] {e}")

        return result

    async def _process_novel(
        self,
        novel: Novel,
        result: PipelineResult,
    ) -> PipelineResult:
        """Process a parsed novel.

        Args:
            novel: Parsed novel
            result: Result object to update

        Returns:
            Updated result
        """
        # Translate title first
        console.print("[blue]Translating title...[/blue]")
        translated_title = await self.translator.translate_title(novel.title)
        console.print(f"  {novel.title} → {translated_title}")

        # Create output directory with translated title
        safe_title = safe_filename(translated_title)
        novel_output_dir = ensure_dir(self.config.output_dir / safe_title)
        result.output_dir = novel_output_dir

        # Translate chapters
        console.print("[blue]Translating chapters...[/blue]")
        translated_chapters = await self._translate_chapters(novel.chapters)

        # Create translated novel with translated title
        translated_novel = Novel(
            title=translated_title,
            author=novel.author,
            language="chinese",
            chapters=translated_chapters,
            metadata={
                **novel.metadata,
                "translated_at": datetime.now().isoformat(),
                "original_language": novel.language,
                "original_title": novel.title,
            },
        )

        result.chapters_processed = len(translated_chapters)
        result.novel_title = translated_title

        # Save novel format
        console.print("[blue]Saving novel format...[/blue]")
        novel_path = novel_output_dir / f"{safe_title}.txt"
        self.novel_formatter.save(translated_novel, novel_path)
        result.novel_format_path = novel_path

        # Save TTS format and generate audio if enabled
        if self.config.generate_audio:
            console.print("[blue]Saving TTS format...[/blue]")
            tts_path = novel_output_dir / f"{safe_title}_tts.txt"
            self.tts_formatter.save(translated_novel, tts_path)
            result.tts_format_path = tts_path

            console.print("[blue]Generating audio...[/blue]")
            audio_dir = ensure_dir(novel_output_dir / "audio")
            audio_paths = await self._generate_audio(translated_novel, audio_dir)
            result.audio_paths = audio_paths

        # Save metadata
        metadata_path = novel_output_dir / "metadata.json"
        self._save_metadata(novel, translated_novel, result, metadata_path)
        result.metadata["path"] = str(metadata_path)

        console.print(f"[green]Complete![/green] Output: {novel_output_dir}")

        return result

    async def _translate_chapters(
        self,
        chapters: list[Chapter],
    ) -> list[Chapter]:
        """Translate all chapters.

        Args:
            chapters: Chapters to translate

        Returns:
            Translated chapters
        """
        semaphore = asyncio.Semaphore(self.config.max_concurrent_translations)
        translated = []

        async def translate_one(chapter: Chapter) -> Chapter:
            async with semaphore:
                console.print(f"  Translating: {chapter.title}")
                result = await self.translator.translate_chapter(
                    chapter.content,
                    chapter.title,
                )
                # Use translated title if available
                translated_title = result.metadata.get("translated_title", chapter.title)
                return Chapter(
                    number=chapter.number,
                    title=translated_title,
                    content=result.translated_text,
                    metadata={
                        **chapter.metadata,
                        "original_title": chapter.title,
                        "original_language": result.source_language,
                    },
                )

        tasks = [translate_one(ch) for ch in chapters]
        translated = await asyncio.gather(*tasks)

        return list(translated)

    async def _generate_audio(
        self,
        novel: Novel,
        output_dir: Path,
    ) -> list[Path]:
        """Generate audio for all chapters.

        Args:
            novel: Translated novel
            output_dir: Audio output directory

        Returns:
            List of audio file paths
        """
        chapter_texts = self.tts_formatter.get_chapter_texts(novel)
        audio_paths = []

        for i, text in enumerate(chapter_texts):
            console.print(f"  Generating audio: Chapter {i + 1}")
            try:
                audio_path = output_dir / f"chapter_{i + 1:03d}.wav"
                await self.tts_client.generate_chapter_audio(text, audio_path)
                audio_paths.append(audio_path)
            except Exception as e:
                console.print(f"  [yellow]Audio failed for chapter {i + 1}: {e}[/yellow]")

        return audio_paths

    def _save_metadata(
        self,
        original: Novel,
        translated: Novel,
        result: PipelineResult,
        output_path: Path,
    ) -> None:
        """Save processing metadata."""
        metadata = {
            "title": original.title,
            "author": original.author,
            "original_language": original.language,
            "source_url": result.source_url,
            "chapters": len(translated.chapters),
            "total_words": translated.total_words,
            "processed_at": datetime.now().isoformat(),
            "outputs": {
                "novel_format": str(result.novel_format_path) if result.novel_format_path else None,
                "tts_format": str(result.tts_format_path) if result.tts_format_path else None,
                "audio_files": [str(p) for p in result.audio_paths],
            },
            "errors": result.errors,
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)

    async def process_batch(
        self,
        sources: list[str],
    ) -> list[PipelineResult]:
        """Process multiple sources (URLs or file paths).

        Args:
            sources: List of URLs or file paths

        Returns:
            List of pipeline results
        """
        results = []

        for i, source in enumerate(sources):
            console.print(f"\n[bold]Processing {i + 1}/{len(sources)}:[/bold] {source}")

            if source.startswith(('http://', 'https://')):
                result = await self.process_url(source)
            else:
                result = await self.process_file(Path(source))

            results.append(result)

            # Delay between sources
            if i < len(sources) - 1:
                await asyncio.sleep(2)

        return results

    async def process_url_list_file(self, file_path: Path) -> list[PipelineResult]:
        """Process URLs from a file (one per line).

        Args:
            file_path: Path to file containing URLs

        Returns:
            List of pipeline results
        """
        with open(file_path, 'r') as f:
            urls = [line.strip() for line in f if line.strip() and not line.startswith('#')]

        return await self.process_batch(urls)
