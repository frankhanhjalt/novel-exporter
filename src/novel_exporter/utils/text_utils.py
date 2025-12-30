"""Text processing utilities."""

import re
from typing import Iterator

import chardet


def detect_language(text: str) -> str:
    """Detect the language of the given text.

    Args:
        text: Text to analyze

    Returns:
        Language code: 'english', 'japanese', 'chinese', or 'unknown'
    """
    # Count character types
    japanese_chars = len(re.findall(r'[\u3040-\u309F\u30A0-\u30FF]', text))  # Hiragana + Katakana
    chinese_chars = len(re.findall(r'[\u4E00-\u9FFF]', text))  # CJK Unified
    english_chars = len(re.findall(r'[a-zA-Z]', text))
    total_alpha = japanese_chars + chinese_chars + english_chars

    if total_alpha == 0:
        return "unknown"

    # Japanese has hiragana/katakana which Chinese doesn't
    if japanese_chars > 0 and japanese_chars / total_alpha > 0.05:
        return "japanese"

    # If mostly Chinese characters without Japanese kana
    if chinese_chars / total_alpha > 0.3:
        return "chinese"

    # If mostly English
    if english_chars / total_alpha > 0.5:
        return "english"

    return "unknown"


def clean_text(text: str) -> str:
    """Clean and normalize text for processing.

    Args:
        text: Raw text to clean

    Returns:
        Cleaned text
    """
    # Normalize whitespace
    text = re.sub(r'\r\n', '\n', text)
    text = re.sub(r'\r', '\n', text)

    # Remove excessive blank lines (keep max 2)
    text = re.sub(r'\n{4,}', '\n\n\n', text)

    # Remove leading/trailing whitespace from lines
    lines = [line.strip() for line in text.split('\n')]
    text = '\n'.join(lines)

    # Remove leading/trailing whitespace from entire text
    text = text.strip()

    return text


def split_text_for_tts(text: str, max_length: int = 500) -> Iterator[str]:
    """Split text into chunks suitable for TTS processing.

    Splits at sentence boundaries when possible.

    Args:
        text: Text to split
        max_length: Maximum characters per chunk

    Yields:
        Text chunks
    """
    # Clean the text first
    text = clean_text(text)

    # Split into paragraphs
    paragraphs = text.split('\n\n')

    current_chunk = ""

    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue

        # If paragraph fits in current chunk
        if len(current_chunk) + len(paragraph) + 2 <= max_length:
            if current_chunk:
                current_chunk += "\n\n" + paragraph
            else:
                current_chunk = paragraph
        else:
            # Yield current chunk if not empty
            if current_chunk:
                yield current_chunk
                current_chunk = ""

            # If paragraph is too long, split by sentences
            if len(paragraph) > max_length:
                sentences = split_into_sentences(paragraph)
                for sentence in sentences:
                    if len(current_chunk) + len(sentence) + 1 <= max_length:
                        if current_chunk:
                            current_chunk += " " + sentence
                        else:
                            current_chunk = sentence
                    else:
                        if current_chunk:
                            yield current_chunk
                        # If single sentence is too long, split by length
                        if len(sentence) > max_length:
                            yield from split_long_text(sentence, max_length)
                            current_chunk = ""
                        else:
                            current_chunk = sentence
            else:
                current_chunk = paragraph

    # Yield remaining text
    if current_chunk:
        yield current_chunk


def split_into_sentences(text: str) -> list[str]:
    """Split text into sentences.

    Args:
        text: Text to split

    Returns:
        List of sentences
    """
    # Handle Chinese/Japanese sentence endings
    pattern = r'(?<=[。！？.!?])\s*'
    sentences = re.split(pattern, text)
    return [s.strip() for s in sentences if s.strip()]


def split_long_text(text: str, max_length: int) -> Iterator[str]:
    """Split long text at word/character boundaries.

    Args:
        text: Text to split
        max_length: Maximum characters per chunk

    Yields:
        Text chunks
    """
    while len(text) > max_length:
        # Find a good split point
        split_point = max_length

        # Try to split at a space (for English)
        space_pos = text.rfind(' ', 0, max_length)
        if space_pos > max_length * 0.5:
            split_point = space_pos

        # Try to split at punctuation
        for punct in ['，', ',', '、', '；', ';', '：', ':']:
            punct_pos = text.rfind(punct, 0, max_length)
            if punct_pos > max_length * 0.7:
                split_point = punct_pos + 1
                break

        yield text[:split_point].strip()
        text = text[split_point:].strip()

    if text:
        yield text


def prepare_for_tts(text: str) -> str:
    """Prepare text specifically for TTS output.

    Removes or replaces elements that don't work well with TTS.

    Args:
        text: Text to prepare

    Returns:
        TTS-ready text
    """
    # Remove chapter markers that might be read literally
    text = re.sub(r'^第[一二三四五六七八九十百千\d]+[章节回]', '', text, flags=re.MULTILINE)

    # Replace common symbols with spoken equivalents or remove
    replacements = {
        '...': '，',
        '……': '，',
        '——': '，',
        '「': '',
        '」': '',
        '『': '',
        '』': '',
        '"': '',
        '"': '',
        '《': '',
        '》': '',
        '*': '',
        '#': '',
        '~': '',
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    # Remove excessive punctuation
    text = re.sub(r'[，,]{2,}', '，', text)
    text = re.sub(r'[。.]{2,}', '。', text)

    # Clean up whitespace
    text = clean_text(text)

    return text


def read_file_content(file_path: str) -> tuple[str, str]:
    """Read file content with automatic encoding detection.

    Args:
        file_path: Path to the file

    Returns:
        Tuple of (content, detected_encoding)
    """
    with open(file_path, 'rb') as f:
        raw_data = f.read()

    detected = chardet.detect(raw_data)
    encoding = detected.get('encoding', 'utf-8') or 'utf-8'

    try:
        content = raw_data.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        # Fallback to utf-8 with error handling
        content = raw_data.decode('utf-8', errors='replace')
        encoding = 'utf-8'

    return content, encoding
