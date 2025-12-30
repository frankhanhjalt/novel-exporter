"""TTS-optimized output formatter."""

import re
from pathlib import Path

from ..parsers.base import Novel
from ..utils.text_utils import prepare_for_tts
from .base import BaseFormatter


class TTSFormatter(BaseFormatter):
    """Formatter optimized for text-to-speech output.

    Removes or converts elements that don't work well with TTS,
    adds natural pauses, and formats for audio listening.
    """

    def __init__(
        self,
        add_chapter_announcements: bool = True,
        pause_marker: str = "...",
        long_pause_marker: str = "......",
    ):
        """Initialize TTS formatter.

        Args:
            add_chapter_announcements: Add spoken chapter titles
            pause_marker: Marker for short pauses
            long_pause_marker: Marker for long pauses (scene breaks)
        """
        self.add_chapter_announcements = add_chapter_announcements
        self.pause_marker = pause_marker
        self.long_pause_marker = long_pause_marker

    def format(self, novel: Novel) -> str:
        """Format novel for TTS.

        Args:
            novel: Novel to format

        Returns:
            TTS-optimized text
        """
        parts = []

        # Opening
        if self.add_chapter_announcements:
            parts.append(f"{novel.title}，作者{novel.author}。")
            parts.append(self.long_pause_marker)

        # Chapters
        for chapter in novel.chapters:
            parts.append(self._format_chapter_for_tts(chapter))
            parts.append(self.long_pause_marker)

        # Closing
        parts.append("全文完。")

        return "\n\n".join(parts)

    def _format_chapter_for_tts(self, chapter) -> str:
        """Format a chapter for TTS."""
        parts = []

        # Chapter announcement
        if self.add_chapter_announcements and chapter.title:
            # Convert number to spoken form
            num_spoken = self._number_to_chinese(chapter.number)
            parts.append(f"第{num_spoken}章，{chapter.title}。")
            parts.append(self.pause_marker)

        # Process content
        content = prepare_for_tts(chapter.content)
        content = self._enhance_for_speech(content)
        parts.append(content)

        return "\n".join(parts)

    def _enhance_for_speech(self, text: str) -> str:
        """Enhance text for natural speech.

        Args:
            text: Text to enhance

        Returns:
            Enhanced text
        """
        # Add pauses after paragraph breaks
        text = re.sub(r'\n\n+', f'\n{self.pause_marker}\n', text)

        # Add slight pauses for scene breaks indicated by ---
        text = re.sub(r'---+', self.long_pause_marker, text)

        # Handle dialogue - add slight pause before speech
        text = re.sub(r'([。！？])\s*"', r'\1，"', text)

        # Expand common abbreviations for Chinese
        expansions = {
            'etc.': '等等',
            'e.g.': '例如',
            'i.e.': '也就是说',
            'vs': '对',
            'VS': '对',
        }
        for abbr, expanded in expansions.items():
            text = text.replace(abbr, expanded)

        # Remove any remaining special characters that might confuse TTS
        text = re.sub(r'[#*_~`]', '', text)

        # Ensure proper spacing
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'\n ', '\n', text)

        return text.strip()

    def _number_to_chinese(self, num: int) -> str:
        """Convert number to Chinese characters.

        Args:
            num: Number to convert

        Returns:
            Chinese representation
        """
        if num <= 0:
            return str(num)

        digits = ['零', '一', '二', '三', '四', '五', '六', '七', '八', '九']
        units = ['', '十', '百', '千']

        if num < 10:
            return digits[num]
        elif num < 100:
            tens = num // 10
            ones = num % 10
            result = ''
            if tens == 1:
                result = '十'
            else:
                result = digits[tens] + '十'
            if ones > 0:
                result += digits[ones]
            return result
        elif num < 1000:
            hundreds = num // 100
            remainder = num % 100
            result = digits[hundreds] + '百'
            if remainder > 0:
                if remainder < 10:
                    result += '零' + digits[remainder]
                else:
                    result += self._number_to_chinese(remainder)
            return result
        else:
            # For larger numbers, just use digits
            return str(num)

    def save(self, novel: Novel, output_path: Path) -> Path:
        """Save TTS-formatted novel to file.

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
        """Save each chapter as a separate TTS file.

        Args:
            novel: Novel to save
            output_dir: Output directory

        Returns:
            List of saved file paths
        """
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = []

        for chapter in novel.chapters:
            filename = f"{chapter.number:03d}_tts.txt"
            path = output_dir / filename

            content = self._format_chapter_for_tts(chapter)

            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)

            paths.append(path)

        return paths

    def get_chapter_texts(self, novel: Novel) -> list[str]:
        """Get TTS-formatted text for each chapter.

        Args:
            novel: Novel to process

        Returns:
            List of TTS-ready chapter texts
        """
        return [self._format_chapter_for_tts(ch) for ch in novel.chapters]
