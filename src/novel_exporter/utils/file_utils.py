"""File system utilities."""

import re
import unicodedata
from pathlib import Path

import chardet


def ensure_dir(path: Path) -> Path:
    """Ensure a directory exists, creating it if necessary.

    Args:
        path: Directory path

    Returns:
        The same path for chaining
    """
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_filename(name: str, max_length: int = 200) -> str:
    """Convert a string to a safe filename.

    Args:
        name: Original name
        max_length: Maximum filename length

    Returns:
        Safe filename string
    """
    # Normalize unicode
    name = unicodedata.normalize('NFKC', name)

    # Remove or replace invalid characters
    # Keep Chinese/Japanese characters, alphanumeric, spaces, hyphens, underscores
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', name)

    # Replace spaces with underscores
    name = re.sub(r'\s+', '_', name)

    # Remove leading/trailing dots and spaces
    name = name.strip('. ')

    # Truncate if too long (preserve extension if present)
    if len(name) > max_length:
        name = name[:max_length]

    # Fallback for empty names
    if not name:
        name = "unnamed"

    return name


def read_file_with_encoding(file_path: Path) -> tuple[str, str]:
    """Read a file with automatic encoding detection.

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
        content = raw_data.decode('utf-8', errors='replace')
        encoding = 'utf-8'

    return content, encoding


def get_output_paths(
    input_path: Path,
    output_dir: Path,
    novel_title: str,
) -> dict[str, Path]:
    """Generate output paths for a novel.

    Args:
        input_path: Original input file path
        output_dir: Base output directory
        novel_title: Title of the novel

    Returns:
        Dictionary with paths for different outputs
    """
    safe_title = safe_filename(novel_title)

    novel_dir = ensure_dir(output_dir / safe_title)
    novel_format_dir = ensure_dir(novel_dir / "novel_format")
    tts_format_dir = ensure_dir(novel_dir / "tts_format")
    audio_dir = ensure_dir(novel_dir / "audio")

    return {
        "base_dir": novel_dir,
        "novel_format_dir": novel_format_dir,
        "tts_format_dir": tts_format_dir,
        "audio_dir": audio_dir,
        "novel_full": novel_format_dir / f"{safe_title}_full.txt",
        "tts_full": tts_format_dir / f"{safe_title}_tts.txt",
        "metadata": novel_dir / "metadata.json",
    }


def list_input_files(input_dir: Path, extensions: list[str] | None = None) -> list[Path]:
    """List all input files in a directory.

    Args:
        input_dir: Directory to scan
        extensions: List of file extensions to include (e.g., ['.txt', '.epub'])

    Returns:
        List of file paths
    """
    if extensions is None:
        extensions = ['.txt', '.epub', '.html', '.htm']

    files = []
    for ext in extensions:
        files.extend(input_dir.glob(f'*{ext}'))
        files.extend(input_dir.glob(f'**/*{ext}'))

    # Remove duplicates and sort
    files = sorted(set(files))

    return files
