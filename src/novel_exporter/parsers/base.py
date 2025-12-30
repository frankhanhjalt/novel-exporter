"""Base parser classes and data structures."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Chapter:
    """Represents a single chapter in a novel."""

    number: int
    title: str
    content: str
    word_count: int = 0
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Calculate word count after initialization."""
        if not self.word_count:
            # Count words (handles both CJK and Western text)
            import re
            # CJK characters
            cjk_count = len(re.findall(r'[\u4e00-\u9fff\u3040-\u309f\u30a0-\u30ff]', self.content))
            # Western words
            western_count = len(re.findall(r'[a-zA-Z]+', self.content))
            self.word_count = cjk_count + western_count


@dataclass
class Novel:
    """Represents a complete novel."""

    title: str
    author: str = "Unknown"
    language: str = "unknown"
    chapters: list[Chapter] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)
    source_path: Path | None = None

    @property
    def total_words(self) -> int:
        """Get total word count across all chapters."""
        return sum(ch.word_count for ch in self.chapters)

    @property
    def chapter_count(self) -> int:
        """Get number of chapters."""
        return len(self.chapters)

    def get_chapter(self, number: int) -> Chapter | None:
        """Get a chapter by number.

        Args:
            number: Chapter number (1-indexed)

        Returns:
            Chapter if found, None otherwise
        """
        for chapter in self.chapters:
            if chapter.number == number:
                return chapter
        return None

    def get_full_text(self, include_titles: bool = True) -> str:
        """Get the full text of the novel.

        Args:
            include_titles: Whether to include chapter titles

        Returns:
            Full novel text
        """
        parts = []
        for chapter in self.chapters:
            if include_titles and chapter.title:
                parts.append(f"# {chapter.title}\n\n{chapter.content}")
            else:
                parts.append(chapter.content)
        return "\n\n---\n\n".join(parts)


class BaseParser(ABC):
    """Abstract base class for novel parsers."""

    supported_extensions: list[str] = []

    @abstractmethod
    def parse(self, file_path: Path) -> Novel:
        """Parse a file into a Novel object.

        Args:
            file_path: Path to the file to parse

        Returns:
            Parsed Novel object
        """
        pass

    @abstractmethod
    def can_parse(self, file_path: Path) -> bool:
        """Check if this parser can handle the given file.

        Args:
            file_path: Path to the file

        Returns:
            True if this parser can handle the file
        """
        pass

    def _detect_chapters(self, content: str) -> list[tuple[str, str]]:
        """Detect chapters in content using common patterns.

        Args:
            content: Full text content

        Returns:
            List of (title, content) tuples
        """
        import re

        # Common chapter patterns
        patterns = [
            # Chinese patterns
            r'^第[一二三四五六七八九十百千\d]+[章节回].*$',
            r'^[一二三四五六七八九十]+、.*$',
            # English patterns
            r'^Chapter\s+\d+.*$',
            r'^CHAPTER\s+\d+.*$',
            r'^Part\s+\d+.*$',
            # Japanese patterns
            r'^第[一二三四五六七八九十百\d]+話.*$',
            r'^第[一二三四五六七八九十百\d]+章.*$',
        ]

        combined_pattern = '|'.join(f'({p})' for p in patterns)

        # Find all chapter headers
        matches = list(re.finditer(combined_pattern, content, re.MULTILINE))

        if not matches:
            # No chapters found, treat entire content as one chapter
            return [("", content)]

        chapters = []
        for i, match in enumerate(matches):
            title = match.group(0).strip()
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
            chapter_content = content[start:end].strip()
            chapters.append((title, chapter_content))

        return chapters

    def _extract_title_from_path(self, file_path: Path) -> str:
        """Extract a title from the file path.

        Args:
            file_path: Path to the file

        Returns:
            Extracted title
        """
        # Remove extension and clean up
        title = file_path.stem

        # Replace underscores and hyphens with spaces
        title = title.replace('_', ' ').replace('-', ' ')

        # Clean up multiple spaces
        import re
        title = re.sub(r'\s+', ' ', title)

        return title.strip()
