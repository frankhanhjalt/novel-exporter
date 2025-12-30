"""Unified URL parser that dispatches to appropriate scraper."""

from pathlib import Path
from urllib.parse import urlparse

from .anti_scrape import ScraperConfig
from .base import BaseParser, Novel
from .literotica_scraper import LiteroticaScraper
from .pixiv_scraper import PixivScraper


class URLParser(BaseParser):
    """Unified parser that handles URLs from supported sites."""

    supported_extensions = []

    def __init__(
        self,
        config: ScraperConfig | None = None,
        pixiv_session: str | None = None,
    ):
        """Initialize URL parser with scrapers.

        Args:
            config: Shared scraper configuration
            pixiv_session: Pixiv PHPSESSID for authenticated access
        """
        self.config = config or ScraperConfig()
        self.literotica = LiteroticaScraper(config)
        self.pixiv = PixivScraper(config, php_session_id=pixiv_session)

        self._scrapers = {
            'literotica.com': self.literotica,
            'www.literotica.com': self.literotica,
            'pixiv.net': self.pixiv,
            'www.pixiv.net': self.pixiv,
        }

    def can_parse(self, file_path) -> bool:
        """Check if this URL can be parsed."""
        url = str(file_path)
        if not url.startswith(('http://', 'https://')):
            return False

        parsed = urlparse(url)
        return parsed.netloc.lower() in self._scrapers

    def parse(self, file_path) -> Novel:
        """Parse a URL to a Novel object."""
        import asyncio
        return asyncio.run(self.parse_async(str(file_path)))

    async def parse_async(self, url: str) -> Novel:
        """Parse a URL asynchronously.

        Args:
            url: URL to parse

        Returns:
            Parsed Novel object

        Raises:
            ValueError: If URL is not from a supported site
        """
        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        scraper = self._scrapers.get(domain)
        if not scraper:
            raise ValueError(
                f"Unsupported URL domain: {domain}. "
                f"Supported: {', '.join(self._scrapers.keys())}"
            )

        return await scraper.parse_async(url)

    def get_scraper_for_url(self, url: str) -> BaseParser | None:
        """Get the appropriate scraper for a URL.

        Args:
            url: URL to check

        Returns:
            Scraper instance or None
        """
        parsed = urlparse(url)
        return self._scrapers.get(parsed.netloc.lower())

    @staticmethod
    def is_supported_url(url: str) -> bool:
        """Check if a URL is from a supported site.

        Args:
            url: URL to check

        Returns:
            True if supported
        """
        supported_domains = [
            'literotica.com',
            'www.literotica.com',
            'pixiv.net',
            'www.pixiv.net',
        ]

        try:
            parsed = urlparse(url)
            return parsed.netloc.lower() in supported_domains
        except Exception:
            return False

    @staticmethod
    def extract_source_name(url: str) -> str:
        """Extract source name from URL.

        Args:
            url: URL to extract from

        Returns:
            Source name (e.g., 'literotica', 'pixiv')
        """
        if 'literotica' in url.lower():
            return 'literotica'
        if 'pixiv' in url.lower():
            return 'pixiv'
        return 'unknown'
