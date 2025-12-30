"""Anti-scraping countermeasures for web scrapers."""

import asyncio
import random
from dataclasses import dataclass, field
from typing import Any

import httpx


USER_AGENTS = [
    # Chrome Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    # Chrome Mac
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    # Firefox Windows
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    # Firefox Mac
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:133.0) Gecko/20100101 Firefox/133.0",
    # Safari
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15",
    # Edge
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
]

ACCEPT_LANGUAGES = [
    "en-US,en;q=0.9",
    "en-GB,en;q=0.9,en-US;q=0.8",
    "en-US,en;q=0.9,ja;q=0.8",
    "ja,en-US;q=0.9,en;q=0.8",
    "zh-CN,zh;q=0.9,en;q=0.8",
]


@dataclass
class ScraperConfig:
    """Configuration for anti-scraping measures."""

    min_delay: float = 2.0
    max_delay: float = 5.0
    max_retries: int = 3
    retry_delay: float = 10.0
    timeout: float = 30.0
    rotate_user_agent: bool = True
    random_delays: bool = True
    cookies: dict[str, str] = field(default_factory=dict)
    proxy: str | None = None


class StealthClient:
    """HTTP client with anti-detection features."""

    def __init__(self, config: ScraperConfig | None = None):
        self.config = config or ScraperConfig()
        self._request_count = 0
        self._last_request_time = 0.0

    def _get_headers(self, referer: str | None = None) -> dict[str, str]:
        """Generate browser-like headers."""
        ua = random.choice(USER_AGENTS) if self.config.rotate_user_agent else USER_AGENTS[0]

        headers = {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": random.choice(ACCEPT_LANGUAGES),
            "Accept-Encoding": "identity",  # Disable compression for simpler handling
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none" if not referer else "same-origin",
            "Sec-Fetch-User": "?1",
            "Cache-Control": "max-age=0",
        }

        if referer:
            headers["Referer"] = referer

        return headers

    async def _apply_delay(self) -> None:
        """Apply random delay between requests."""
        if self.config.random_delays:
            delay = random.uniform(self.config.min_delay, self.config.max_delay)
            # Add extra jitter
            delay += random.random() * 0.5
            await asyncio.sleep(delay)

    def _get_client_kwargs(self) -> dict[str, Any]:
        """Get kwargs for httpx client."""
        kwargs: dict[str, Any] = {
            "timeout": self.config.timeout,
            "follow_redirects": True,
        }

        if self.config.proxy:
            kwargs["proxies"] = {"all://": self.config.proxy}

        return kwargs

    async def get(
        self,
        url: str,
        referer: str | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Make a GET request with anti-detection measures.

        Args:
            url: URL to fetch
            referer: Optional referer header
            extra_headers: Additional headers to include

        Returns:
            HTTP response

        Raises:
            httpx.HTTPError: On request failure after retries
        """
        await self._apply_delay()

        headers = self._get_headers(referer)
        if extra_headers:
            headers.update(extra_headers)

        last_error = None

        for attempt in range(self.config.max_retries):
            try:
                async with httpx.AsyncClient(**self._get_client_kwargs()) as client:
                    if self.config.cookies:
                        for name, value in self.config.cookies.items():
                            client.cookies.set(name, value)

                    response = await client.get(url, headers=headers)

                    # Check for rate limiting or blocking
                    if response.status_code == 429:
                        wait_time = self.config.retry_delay * (attempt + 1)
                        await asyncio.sleep(wait_time)
                        continue

                    if response.status_code == 403:
                        # Might be blocked, wait longer and change UA
                        await asyncio.sleep(self.config.retry_delay * 2)
                        continue

                    response.raise_for_status()
                    self._request_count += 1
                    return response

            except httpx.HTTPError as e:
                last_error = e
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_delay * (attempt + 1))
                continue

        raise last_error or httpx.HTTPError("Max retries exceeded")

    async def get_with_session(
        self,
        urls: list[str],
        base_referer: str | None = None,
    ) -> list[httpx.Response]:
        """Fetch multiple URLs maintaining session consistency.

        Args:
            urls: List of URLs to fetch
            base_referer: Initial referer

        Returns:
            List of responses
        """
        responses = []
        referer = base_referer

        for url in urls:
            response = await self.get(url, referer=referer)
            responses.append(response)
            referer = url  # Use previous URL as referer

        return responses


def extract_cookies_from_browser(browser: str = "chrome") -> dict[str, str]:
    """Extract cookies from browser (placeholder for future implementation).

    Args:
        browser: Browser name

    Returns:
        Dictionary of cookies
    """
    # This would require browser_cookie3 or similar
    # For now, return empty dict - users can provide cookies manually
    return {}
