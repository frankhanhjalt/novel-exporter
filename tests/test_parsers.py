"""Tests for novel parsers."""

import pytest
from pathlib import Path

from novel_exporter.parsers.base import Chapter, Novel
from novel_exporter.parsers.txt_parser import TxtParser
from novel_exporter.parsers.url_parser import URLParser
from novel_exporter.utils.text_utils import detect_language, split_text_for_tts


class TestChapter:
    def test_word_count_english(self):
        chapter = Chapter(
            number=1,
            title="Test Chapter",
            content="This is a test with some words.",
        )
        assert chapter.word_count > 0

    def test_word_count_chinese(self):
        chapter = Chapter(
            number=1,
            title="测试章节",
            content="这是一个中文测试。",
        )
        assert chapter.word_count == 8  # 8 Chinese characters


class TestNovel:
    def test_total_words(self):
        novel = Novel(
            title="Test Novel",
            chapters=[
                Chapter(number=1, title="Ch1", content="Hello world"),
                Chapter(number=2, title="Ch2", content="More text here"),
            ],
        )
        assert novel.total_words > 0
        assert novel.chapter_count == 2

    def test_get_chapter(self):
        novel = Novel(
            title="Test",
            chapters=[
                Chapter(number=1, title="First", content="Content 1"),
                Chapter(number=2, title="Second", content="Content 2"),
            ],
        )
        ch = novel.get_chapter(2)
        assert ch is not None
        assert ch.title == "Second"


class TestLanguageDetection:
    def test_english(self):
        text = "This is English text with some words."
        assert detect_language(text) == "english"

    def test_japanese(self):
        text = "これは日本語のテストです。"
        assert detect_language(text) == "japanese"

    def test_chinese(self):
        text = "这是中文测试内容。"
        assert detect_language(text) == "chinese"


class TestTextSplitting:
    def test_split_short_text(self):
        text = "Short text."
        chunks = list(split_text_for_tts(text, max_length=100))
        assert len(chunks) == 1

    def test_split_long_text(self):
        text = "Paragraph one.\n\nParagraph two.\n\nParagraph three."
        chunks = list(split_text_for_tts(text, max_length=20))
        assert len(chunks) >= 2


class TestURLParser:
    def test_literotica_detection(self):
        parser = URLParser()
        assert parser.can_parse("https://www.literotica.com/s/story")
        assert parser.can_parse("https://literotica.com/s/story")

    def test_pixiv_detection(self):
        parser = URLParser()
        assert parser.can_parse("https://www.pixiv.net/novel/show.php?id=123")
        assert parser.can_parse("https://pixiv.net/novel/show.php?id=123")

    def test_unsupported_url(self):
        parser = URLParser()
        assert not parser.can_parse("https://example.com/story")

    def test_is_supported_url_static(self):
        assert URLParser.is_supported_url("https://www.literotica.com/s/test")
        assert URLParser.is_supported_url("https://pixiv.net/novel/show.php?id=1")
        assert not URLParser.is_supported_url("https://google.com")
