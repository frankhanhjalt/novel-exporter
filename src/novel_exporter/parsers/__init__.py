"""Input parsers for novels from files and URLs."""

from .base import BaseParser, Chapter, Novel
from .txt_parser import TxtParser
from .literotica_scraper import LiteroticaScraper
from .pixiv_scraper import PixivScraper
from .url_parser import URLParser

__all__ = [
    "BaseParser",
    "Chapter",
    "Novel",
    "TxtParser",
    "LiteroticaScraper",
    "PixivScraper",
    "URLParser",
]
