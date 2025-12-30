"""Scraper for Literotica.com stories."""

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ..utils.text_utils import clean_text
from .anti_scrape import ScraperConfig, StealthClient
from .base import BaseParser, Chapter, Novel


class LiteroticaScraper(BaseParser):
    """Scraper for Literotica.com stories with anti-detection measures."""

    supported_extensions = []  # URL-based, no file extensions
    BASE_URL = "https://www.literotica.com"

    def __init__(self, config: ScraperConfig | None = None):
        """Initialize the scraper.

        Args:
            config: Scraper configuration for anti-detection
        """
        self.config = config or ScraperConfig(
            min_delay=3.0,
            max_delay=7.0,
            max_retries=3,
        )
        self.client = StealthClient(self.config)

    def can_parse(self, file_path) -> bool:
        """Check if this is a Literotica URL."""
        url = str(file_path)
        return "literotica.com" in url.lower()

    def parse(self, file_path) -> Novel:
        """Synchronous wrapper for async parsing."""
        import asyncio
        return asyncio.run(self.parse_async(str(file_path)))

    async def parse_async(self, url: str) -> Novel:
        """Parse a Literotica story URL.

        Args:
            url: Story URL (can be any page of multi-page story)

        Returns:
            Parsed Novel object
        """
        # Normalize URL to first page
        base_url = self._normalize_url(url)

        # Fetch first page to get story info
        response = await self.client.get(base_url, referer=self.BASE_URL)
        soup = BeautifulSoup(response.text, 'lxml')

        # Extract story metadata
        title = self._extract_title(soup)
        author = self._extract_author(soup)
        category = self._extract_category(soup)
        tags = self._extract_tags(soup)

        # Get all pages
        page_urls = self._get_all_page_urls(soup, base_url)

        # Fetch all pages
        all_content = []

        for i, page_url in enumerate(page_urls):
            if i == 0:
                # Already have first page
                content = self._extract_content(soup)
            else:
                resp = await self.client.get(page_url, referer=page_urls[i - 1])
                page_soup = BeautifulSoup(resp.text, 'lxml')
                content = self._extract_content(page_soup)

            if content:
                all_content.append(content)

        # Combine all pages into one chapter
        full_content = "\n\n".join(all_content)
        full_content = clean_text(full_content)

        chapters = [
            Chapter(
                number=1,
                title=title,
                content=full_content,
                metadata={
                    "category": category,
                    "tags": tags,
                    "source_url": url,
                },
            )
        ]

        # Check for series (multiple parts)
        series_urls = self._get_series_urls(soup, title)
        if series_urls:
            for idx, series_url in enumerate(series_urls[1:], 2):  # Skip first (current)
                try:
                    series_novel = await self._fetch_single_story(series_url)
                    if series_novel:
                        ch = Chapter(
                            number=idx,
                            title=series_novel.title,
                            content=series_novel.chapters[0].content if series_novel.chapters else "",
                            metadata={"source_url": series_url},
                        )
                        chapters.append(ch)
                except Exception:
                    continue

        return Novel(
            title=title,
            author=author,
            language="english",
            chapters=chapters,
            metadata={
                "source": "literotica",
                "source_url": url,
                "category": category,
                "tags": tags,
            },
        )

    async def _fetch_single_story(self, url: str) -> Novel | None:
        """Fetch a single story without series expansion."""
        try:
            response = await self.client.get(url, referer=self.BASE_URL)
            soup = BeautifulSoup(response.text, 'lxml')

            title = self._extract_title(soup)
            content = self._extract_content(soup)

            # Get all pages for this story
            page_urls = self._get_all_page_urls(soup, url)
            all_content = [content] if content else []

            for page_url in page_urls[1:]:
                resp = await self.client.get(page_url, referer=url)
                page_soup = BeautifulSoup(resp.text, 'lxml')
                page_content = self._extract_content(page_soup)
                if page_content:
                    all_content.append(page_content)

            full_content = "\n\n".join(all_content)

            return Novel(
                title=title,
                chapters=[Chapter(number=1, title=title, content=clean_text(full_content))],
            )
        except Exception:
            return None

    def _normalize_url(self, url: str) -> str:
        """Normalize URL to first page."""
        # Remove page parameter
        url = re.sub(r'\?page=\d+', '', url)
        # Ensure proper format
        if not url.startswith('http'):
            url = f"https://www.literotica.com{url}"
        return url

    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract story title."""
        # Try h1 tag first
        h1 = soup.find('h1')
        if h1:
            return h1.get_text().strip()

        # Try title tag
        title_tag = soup.find('title')
        if title_tag:
            title_text = title_tag.get_text()
            # Remove site suffix
            title_text = re.sub(r'\s*[-|]\s*.*?Literotica.*$', '', title_text, flags=re.IGNORECASE)
            return title_text.strip()

        # Try og:title meta
        og_title = soup.find('meta', {'property': 'og:title'})
        if og_title:
            return og_title.get('content', '').strip()

        return "Untitled Story"

    def _extract_author(self, soup: BeautifulSoup) -> str:
        """Extract author name."""
        # Look for author link patterns
        author_patterns = [
            'a[href*="/users/"]',
            'a[href*="/stories/memberpage.php"]',
            '.author-name',
            '[class*="author"]',
        ]

        for pattern in author_patterns:
            elem = soup.select_one(pattern)
            if elem:
                text = elem.get_text().strip()
                if text and len(text) < 100:
                    return text

        return "Unknown"

    def _extract_category(self, soup: BeautifulSoup) -> str:
        """Extract story category."""
        # Look for category links
        cat_patterns = [
            'a[href*="/c/"]',
            '.category',
            '[class*="category"]',
        ]

        for pattern in cat_patterns:
            elem = soup.select_one(pattern)
            if elem:
                text = elem.get_text().strip()
                if text and len(text) < 50:
                    return text

        return "Unknown"

    def _extract_tags(self, soup: BeautifulSoup) -> list[str]:
        """Extract story tags."""
        tags = []

        # Look for tag elements
        tag_container = soup.select('[class*="tag"]')
        for elem in tag_container:
            if elem.name == 'a':
                tag = elem.get_text().strip()
                if tag and len(tag) < 30:
                    tags.append(tag)

        return tags[:10]  # Limit to 10 tags

    def _extract_content(self, soup: BeautifulSoup) -> str:
        """Extract story content from page."""
        # Updated selectors for 2024/2025 Literotica layout
        content_selectors = [
            'div[class*="_article__content"]',
            'div.panel.article',
            'div[class*="article"]',
            'div[class*="story-content"]',
            'div[class*="content"]',
        ]

        for selector in content_selectors:
            content_div = soup.select_one(selector)
            if content_div:
                # Check if it has substantial text
                text = content_div.get_text(strip=True)
                if len(text) > 500:
                    # Remove unwanted elements
                    for unwanted in content_div.select('script, style, nav, header, footer, .ad, .advert, [class*="social"], [class*="share"]'):
                        unwanted.decompose()

                    # Get paragraphs
                    paragraphs = content_div.find_all('p')
                    if paragraphs:
                        text_parts = []
                        for p in paragraphs:
                            p_text = p.get_text().strip()
                            if p_text and len(p_text) > 10:
                                text_parts.append(p_text)
                        if text_parts:
                            return '\n\n'.join(text_parts)

                    # Fallback to all text
                    return content_div.get_text(separator='\n\n')

        return ""

    def _get_all_page_urls(self, soup: BeautifulSoup, base_url: str) -> list[str]:
        """Get all page URLs for multi-page stories."""
        urls = [base_url]

        # Find pagination links
        pagination_patterns = [
            'a[class*="page"]',
            'a[href*="?page="]',
            '.pagination a',
            '[class*="pager"] a',
        ]

        for pattern in pagination_patterns:
            page_links = soup.select(pattern)
            for link in page_links:
                href = link.get('href', '')
                if href and 'page=' in href:
                    full_url = urljoin(base_url, href)
                    if full_url not in urls:
                        urls.append(full_url)

        # Sort by page number
        def get_page_num(u):
            match = re.search(r'page=(\d+)', u)
            return int(match.group(1)) if match else 1

        urls.sort(key=get_page_num)

        return urls

    def _get_series_urls(self, soup: BeautifulSoup, current_title: str) -> list[str]:
        """Get URLs for all stories in a series."""
        series_urls = []

        # Look for series/related stories section
        series_patterns = [
            '[class*="series"]',
            '[class*="related"]',
            '[class*="chapters"]',
        ]

        for pattern in series_patterns:
            series_section = soup.select_one(pattern)
            if series_section:
                links = series_section.select('a[href*="/s/"]')
                for link in links:
                    href = link.get('href', '')
                    if href:
                        full_url = urljoin(self.BASE_URL, href)
                        if full_url not in series_urls:
                            series_urls.append(full_url)

        return series_urls

    async def search_stories(
        self,
        query: str,
        category: str | None = None,
        max_results: int = 20,
    ) -> list[dict[str, str]]:
        """Search for stories.

        Args:
            query: Search query
            category: Optional category filter
            max_results: Maximum number of results

        Returns:
            List of story info dicts with 'title', 'url', 'author'
        """
        search_url = f"{self.BASE_URL}/stories/search.php?query={query}"
        if category:
            search_url += f"&category={category}"

        response = await self.client.get(search_url, referer=self.BASE_URL)
        soup = BeautifulSoup(response.text, 'lxml')

        results = []
        story_items = soup.select('a[href*="/s/"]')

        seen_urls = set()
        for item in story_items:
            href = item.get('href', '')
            if '/s/' in href and href not in seen_urls:
                seen_urls.add(href)
                results.append({
                    'title': item.get_text().strip(),
                    'url': urljoin(self.BASE_URL, href),
                    'author': 'Unknown',
                })

                if len(results) >= max_results:
                    break

        return results
