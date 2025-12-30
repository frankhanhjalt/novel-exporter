"""Novel format output formatter."""

from pathlib import Path

from ..parsers.base import Novel
from .base import BaseFormatter


class NovelFormatter(BaseFormatter):
    """Formatter for standard novel reading format.

    Produces clean, readable output suitable for reading on devices
    or printing.
    """

    def __init__(
        self,
        include_metadata: bool = True,
        include_toc: bool = True,
        chapter_separator: str = "\n\n" + "=" * 50 + "\n\n",
    ):
        """Initialize formatter.

        Args:
            include_metadata: Include title/author header
            include_toc: Include table of contents
            chapter_separator: Separator between chapters
        """
        self.include_metadata = include_metadata
        self.include_toc = include_toc
        self.chapter_separator = chapter_separator

    def format(self, novel: Novel) -> str:
        """Format novel for reading.

        Args:
            novel: Novel to format

        Returns:
            Formatted novel text
        """
        parts = []

        # Table of Contents (only for multi-chapter novels)
        if self.include_toc and len(novel.chapters) > 1:
            parts.append(self._format_toc(novel))

        # Chapters
        for chapter in novel.chapters:
            parts.append(self._format_chapter(chapter))

        return self.chapter_separator.join(filter(None, parts))

    def _format_header(self, novel: Novel) -> str:
        """Format novel header - empty since title is in filename."""
        return ""

    def _format_toc(self, novel: Novel) -> str:
        """Format table of contents."""
        lines = ["目录", "----", ""]

        for chapter in novel.chapters:
            lines.append(f"  {chapter.number}. {chapter.title}")

        lines.append("")

        return "\n".join(lines)

    def _format_chapter(self, chapter) -> str:
        """Format a single chapter."""
        # Just the content, no title (title is in filename)
        return chapter.content

    def save(self, novel: Novel, output_path: Path) -> Path:
        """Save formatted novel to file.

        Args:
            novel: Novel to save
            output_path: Output path

        Returns:
            Path to saved file
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)

        content = self.format(novel)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)

        return output_path

    def save_chapters_separately(
        self,
        novel: Novel,
        output_dir: Path,
    ) -> list[Path]:
        """Save each chapter as a separate file.

        Args:
            novel: Novel to save
            output_dir: Output directory

        Returns:
            List of saved file paths
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = []

        for chapter in novel.chapters:
            filename = f"{chapter.number:03d}_{self._safe_filename(chapter.title)}.txt"
            path = output_dir / filename

            content = self._format_chapter(chapter)

            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)

            paths.append(path)

        return paths

    def _safe_filename(self, name: str) -> str:
        """Convert to safe filename."""
        import re
        name = re.sub(r'[<>:"/\\|?*]', '', name)
        name = re.sub(r'\s+', '_', name)
        return name[:50]
