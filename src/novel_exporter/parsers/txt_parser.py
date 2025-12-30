"""Parser for plain text novel files."""

from pathlib import Path

from ..utils.file_utils import read_file_with_encoding
from ..utils.text_utils import clean_text, detect_language
from .base import BaseParser, Chapter, Novel


class TxtParser(BaseParser):
    """Parser for .txt novel files."""

    supported_extensions = ['.txt']

    def can_parse(self, file_path: Path) -> bool:
        """Check if this parser can handle the given file."""
        return file_path.suffix.lower() in self.supported_extensions

    def parse(self, file_path: Path) -> Novel:
        """Parse a TXT file into a Novel object."""
        content, encoding = read_file_with_encoding(file_path)
        content = clean_text(content)

        # Detect language
        language = detect_language(content)

        # Extract title from filename
        title = self._extract_title_from_path(file_path)

        # Try to detect author from content
        author = self._extract_author(content)

        # Detect and parse chapters
        chapter_data = self._detect_chapters(content)

        chapters = []
        for i, (ch_title, ch_content) in enumerate(chapter_data, 1):
            chapters.append(
                Chapter(
                    number=i,
                    title=ch_title or f"Chapter {i}",
                    content=ch_content,
                    metadata={"source_encoding": encoding},
                )
            )

        return Novel(
            title=title,
            author=author,
            language=language,
            chapters=chapters,
            metadata={
                "source_format": "txt",
                "source_encoding": encoding,
            },
            source_path=file_path,
        )

    def _extract_author(self, content: str) -> str:
        """Try to extract author from content.

        Args:
            content: Novel content

        Returns:
            Author name or 'Unknown'
        """
        import re

        # Common author patterns
        patterns = [
            r'^作者[：:]\s*(.+)$',
            r'^Author[：:]\s*(.+)$',
            r'^著[：:]\s*(.+)$',
            r'^by\s+(.+)$',
        ]

        # Only check first 20 lines
        first_lines = content.split('\n')[:20]
        first_content = '\n'.join(first_lines)

        for pattern in patterns:
            match = re.search(pattern, first_content, re.MULTILINE | re.IGNORECASE)
            if match:
                return match.group(1).strip()

        return "Unknown"
