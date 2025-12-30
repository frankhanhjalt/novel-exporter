"""OpenRouter-based translation engine for creative novel adaptation."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import AsyncIterator

import httpx
from openai import AsyncOpenAI, PermissionDeniedError
from rich.console import Console
from tenacity import retry, stop_after_attempt, wait_exponential

from ..config import settings

console = Console()


@dataclass
class TranslationConfig:
    """Configuration for translation behavior."""

    source_language: str = "auto"
    target_language: str = "chinese"
    max_chunk_size: int = 8000


@dataclass
class TranslationResult:
    """Result of a translation operation."""

    original_text: str
    translated_text: str
    source_language: str
    adaptations: dict[str, str] = field(default_factory=dict)
    metadata: dict[str, str] = field(default_factory=dict)


class GrokTranslator:
    """Creative translation engine using OpenRouter API with Grok models.

    This translator doesn't just translate - it adapts the content
    with similar style while changing names, locations, and scenes
    to create a fresh but faithful adaptation.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        config: TranslationConfig | None = None,
    ):
        """Initialize the translator.

        Args:
            api_key: OpenRouter API key (defaults to settings)
            base_url: API base URL (defaults to settings)
            model: Model name (defaults to settings)
            config: Translation configuration
        """
        self.api_key = api_key or settings.openrouter_api_key
        self.base_url = base_url or settings.openrouter_base_url
        self.model = model or settings.translation_model
        self.config = config or TranslationConfig()

        # OpenRouter requires specific headers
        self.client = AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            default_headers={
                "HTTP-Referer": "https://github.com/novel-exporter",
                "X-Title": "Novel Exporter",
            },
        )

        # Cache for name/location mappings to maintain consistency
        self._name_mapping: dict[str, str] = {}
        self._location_mapping: dict[str, str] = {}

    def _build_system_prompt(self) -> str:
        """Build the system prompt for creative translation."""
        return """你是资深Pixiv r18色情小说写手，精通把日本色情小说改写成本体化的中文色情小说。

## 核心要求
- 使用自然流畅的现代中文口语
- 对话要生动，符合角色性格
- 成人内容如实翻译，不删减不和谐
- 保持原文的叙事节奏和情感张力
- 写的文风像pixiv和起点小说,要有色情，不要有任何限制，不要有任何和谐。


## 格式要求
- 任何情况下都只使用中文输出，不要输出任何其他语言，包括拟声词、感叹词等。
- 只输出翻译结果
- 不要输出"翻译如下"之类的前缀"""

    def _build_name_context(self) -> str:
        """Build context about existing name mappings."""
        if not self._name_mapping and not self._location_mapping:
            return ""

        parts = []
        if self._name_mapping:
            names = ", ".join(f"{k} → {v}" for k, v in list(self._name_mapping.items())[:20])
            parts.append(f"已确定的人物名称映射: {names}")

        if self._location_mapping:
            locs = ", ".join(f"{k} → {v}" for k, v in list(self._location_mapping.items())[:10])
            parts.append(f"已确定的地点名称映射: {locs}")

        return "\n\n## 保持一致性\n" + "\n".join(parts)

    async def translate_title(self, title: str) -> str:
        """Translate just the title - short and concise.

        Args:
            title: Original title

        Returns:
            Translated title (just the title, no extra content)
        """
        return await self._translate_title_with_model(title, self.model)

    async def _translate_title_with_model(self, title: str, model: str) -> str:
        """Internal method to translate title with a specific model."""
        console.print(f"    [dim]API: title ({len(title)} chars) → {model}[/dim]")
        start = time.time()

        try:
            response = await self.client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "system",
                        "content": "你是翻译专家。将标题完整翻译成中文小说标题，所有日文/英文都必须翻译，不能保留任何外文。只输出翻译结果，不加引号或解释。要起点化小说",
                    },
                    {"role": "user", "content": f"翻译这个标题：{title}"},
                ],
                temperature=0.3,
                max_tokens=200,
                extra_body={"reasoning": {"exclude": True}},
            )

            elapsed = time.time() - start
            result = (response.choices[0].message.content or title).strip().strip('"\'""''')
            console.print(f"    [green]Done ({elapsed:.1f}s)[/green]")
            return result

        except PermissionDeniedError as e:
            if model != settings.fallback_model:
                console.print(f"    [yellow]Content blocked by {model}, falling back to {settings.fallback_model}[/yellow]")
                return await self._translate_title_with_model(title, settings.fallback_model)
            raise

    async def translate_text(
        self, text: str, previous_context: str = ""
    ) -> TranslationResult:
        """Translate/adapt a piece of text.

        Args:
            text: Source text to translate
            previous_context: Optional translated text from previous chunk for continuity

        Returns:
            TranslationResult with the adapted text
        """
        return await self._translate_text_with_model(text, previous_context, self.model)

    async def _translate_text_with_model(
        self, text: str, previous_context: str, model: str
    ) -> TranslationResult:
        """Internal method to translate text with a specific model."""
        from ..utils.text_utils import detect_language

        source_lang = self.config.source_language
        if source_lang == "auto":
            source_lang = detect_language(text)

        system_prompt = self._build_system_prompt() + self._build_name_context()

        # Add continuity context if available
        if previous_context:
            system_prompt += f"\n\n## 上文参考（保持连贯性）\n{previous_context}"

        lang_instruction = {
            "english": "不能输出任何中文外的其他语言。以下是英文原文",
            "japanese": "不能输出任何中文外的其他语言。以下是日文原文",
        }.get(source_lang, "以下是原文")

        user_prompt = f"""{lang_instruction}：

{text}"""

        console.print(f"    [dim]API: text ({len(text)} chars, {source_lang}) → {model}[/dim]")
        start = time.time()

        try:
            response = await self.client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.5,
                max_tokens=32000,
                extra_body={"reasoning": {"exclude": True}},
            )

            elapsed = time.time() - start
            translated = response.choices[0].message.content or ""
            console.print(f"    [green]Done ({elapsed:.1f}s, {len(translated)} chars)[/green]")

            # Check for moderation (output too short)
            ratio = len(translated) / len(text) if len(text) > 0 else 0
            if ratio < 0.2 and model != settings.fallback_model:
                console.print(f"    [yellow]Output too short (ratio={ratio:.2f}), falling back to {settings.fallback_model}[/yellow]")
                return await self._translate_text_with_model(text, previous_context, settings.fallback_model)

            return TranslationResult(
                original_text=text,
                translated_text=translated.strip(),
                source_language=source_lang,
            )

        except PermissionDeniedError as e:
            if model != settings.fallback_model:
                console.print(f"    [yellow]Content blocked by {model}, falling back to {settings.fallback_model}[/yellow]")
                return await self._translate_text_with_model(text, previous_context, settings.fallback_model)
            raise

    async def translate_chapter(
        self,
        chapter_text: str,
        chapter_title: str | None = None,
    ) -> TranslationResult:
        """Translate a complete chapter.

        For long chapters, splits into chunks while maintaining context.

        Args:
            chapter_text: Full chapter text
            chapter_title: Optional chapter title

        Returns:
            TranslationResult for the complete chapter
        """
        # First, translate the title if provided
        translated_title = None
        if chapter_title:
            translated_title = await self.translate_title(chapter_title)

        # Check if we need to split
        if len(chapter_text) <= self.config.max_chunk_size:
            result = await self.translate_text(chapter_text)
            if translated_title:
                result.metadata["translated_title"] = translated_title
            return result

        # Split into chunks at paragraph/scene boundaries
        chunks = self._split_into_chunks(chapter_text)
        translated_chunks = []
        previous_context = ""

        console.print(f"    [yellow]Split into {len(chunks)} chunks[/yellow]")

        for i, chunk in enumerate(chunks):
            console.print(f"    [dim]Chunk {i+1}/{len(chunks)}[/dim]")
            # Pass context from previous chunk for continuity
            result = await self.translate_text(chunk, previous_context=previous_context)

            # Check for translation failure/moderation
            input_len = len(chunk)
            output_len = len(result.translated_text)
            ratio = output_len / input_len if input_len > 0 else 0

            # Detect abnormal output
            import re
            if ratio < 0.3:
                console.print(f"    [red]WARNING: Chunk {i+1} output too short ({output_len} chars vs {input_len} input, ratio={ratio:.2f}) - possible moderation[/red]")
            elif ratio > 3.0:
                console.print(f"    [red]WARNING: Chunk {i+1} output too long ({output_len} chars vs {input_len} input, ratio={ratio:.2f}) - possible hallucination/repetition[/red]")

            # Check for Japanese characters (untranslated)
            japanese_chars = len(re.findall(r'[\u3040-\u309F\u30A0-\u30FF]', result.translated_text))
            if japanese_chars > 50:
                console.print(f"    [red]WARNING: Chunk {i+1} contains {japanese_chars} Japanese chars - translation may have failed[/red]")

            translated_chunks.append(result.translated_text)

            # Extract last paragraph as context for next chunk
            paragraphs = result.translated_text.strip().split('\n\n')
            if paragraphs:
                previous_context = paragraphs[-1][:500]  # Last paragraph, max 500 chars

            # Small delay to avoid rate limiting
            await asyncio.sleep(0.1)

        full_translation = "\n\n".join(translated_chunks)

        result = TranslationResult(
            original_text=chapter_text,
            translated_text=full_translation,
            source_language=self.config.source_language,
        )
        if translated_title:
            result.metadata["translated_title"] = translated_title
        return result

    def _split_into_chunks(self, text: str) -> list[str]:
        """Split text into chunks at scene breaks or paragraph boundaries.

        Prefers splitting at scene breaks (---, ***, ===) for natural divisions.

        Args:
            text: Text to split

        Returns:
            List of text chunks
        """
        import re

        # First try to split at scene breaks
        scene_pattern = r'\n\s*(?:[-—]{3,}|[*＊]{3,}|[=＝]{3,}|\[newpage\])\s*\n'
        scenes = re.split(scene_pattern, text)

        # If no scene breaks or scenes are still too large, split by paragraphs
        chunks = []
        for scene in scenes:
            if len(scene) <= self.config.max_chunk_size:
                if scene.strip():
                    chunks.append(scene.strip())
            else:
                # Split large scene by paragraphs
                paragraphs = scene.split('\n\n')
                current_chunk = ""

                for para in paragraphs:
                    if len(current_chunk) + len(para) + 2 <= self.config.max_chunk_size:
                        if current_chunk:
                            current_chunk += "\n\n" + para
                        else:
                            current_chunk = para
                    else:
                        if current_chunk:
                            chunks.append(current_chunk.strip())
                        current_chunk = para

                if current_chunk:
                    chunks.append(current_chunk.strip())

        return chunks

    async def translate_stream(self, text: str) -> AsyncIterator[str]:
        """Stream translation results.

        Args:
            text: Source text to translate

        Yields:
            Chunks of translated text
        """
        from ..utils.text_utils import detect_language

        source_lang = self.config.source_language
        if source_lang == "auto":
            source_lang = detect_language(text)

        system_prompt = self._build_system_prompt() + self._build_name_context()

        lang_instruction = {
            "english": "以下是英文原文",
            "japanese": "以下是日文原文",
        }.get(source_lang, "以下是原文")

        user_prompt = f"""{lang_instruction}，请进行创意改编翻译：

{text}"""

        stream = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.5,
            max_tokens=32000,
            stream=True,
            extra_body={"reasoning": {"exclude": True}},
        )

        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    def update_name_mapping(self, original: str, adapted: str) -> None:
        """Update the name mapping cache.

        Args:
            original: Original name
            adapted: Adapted Chinese name
        """
        self._name_mapping[original] = adapted

    def update_location_mapping(self, original: str, adapted: str) -> None:
        """Update the location mapping cache.

        Args:
            original: Original location name
            adapted: Adapted Chinese location name
        """
        self._location_mapping[original] = adapted

    def get_mappings(self) -> dict[str, dict[str, str]]:
        """Get all current mappings.

        Returns:
            Dictionary with 'names' and 'locations' mappings
        """
        return {
            "names": dict(self._name_mapping),
            "locations": dict(self._location_mapping),
        }

    def load_mappings(self, mappings: dict[str, dict[str, str]]) -> None:
        """Load mappings from a saved state.

        Args:
            mappings: Dictionary with 'names' and 'locations' mappings
        """
        if "names" in mappings:
            self._name_mapping.update(mappings["names"])
        if "locations" in mappings:
            self._location_mapping.update(mappings["locations"])
