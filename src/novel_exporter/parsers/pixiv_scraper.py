"""Scraper for Pixiv.net novels."""

import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..utils.text_utils import clean_text, detect_language
from .anti_scrape import ScraperConfig, StealthClient
from .base import BaseParser, Chapter, Novel


class PixivScraper(BaseParser):
    """Scraper for Pixiv.net novels with anti-detection measures.

    Note: Pixiv requires authentication for most content.
    You need to provide PHPSESSID cookie for authenticated access.
    """

    supported_extensions = []
    BASE_URL = "https://www.pixiv.net"
    AJAX_URL = "https://www.pixiv.net/ajax"

    def __init__(
        self,
        config: ScraperConfig | None = None,
        php_session_id: str | None = None,
    ):
        """Initialize the scraper.

        Args:
            config: Scraper configuration
            php_session_id: Pixiv PHPSESSID cookie for authentication
        """
        base_config = config or ScraperConfig(
            min_delay=2.0,
            max_delay=5.0,
            max_retries=3,
        )

        # Add Pixiv-specific cookies
        if php_session_id:
            base_config.cookies["PHPSESSID"] = php_session_id

        self.config = base_config
        self.client = StealthClient(self.config)
        self.php_session_id = php_session_id

    def can_parse(self, file_path) -> bool:
        """Check if this is a Pixiv URL."""
        url = str(file_path)
        return "pixiv.net" in url.lower() and "/novel" in url.lower()

    def parse(self, file_path) -> Novel:
        """Synchronous wrapper for async parsing."""
        import asyncio
        return asyncio.run(self.parse_async(str(file_path)))

    async def parse_async(self, url: str) -> Novel:
        """Parse a Pixiv novel URL.

        Args:
            url: Novel URL (e.g., https://www.pixiv.net/novel/show.php?id=12345)

        Returns:
            Parsed Novel object
        """
        novel_id = self._extract_novel_id(url)
        if not novel_id:
            raise ValueError(f"Could not extract novel ID from URL: {url}")

        # Fetch novel data via AJAX API
        novel_data = await self._fetch_novel_data(novel_id)

        title = novel_data.get('title', 'Untitled')
        author = novel_data.get('userName', 'Unknown')
        content = novel_data.get('content', '')
        tags = novel_data.get('tags', {}).get('tags', [])
        tag_names = [t.get('tag', '') for t in tags]

        # Process content (Pixiv uses special formatting)
        content = self._process_pixiv_content(content)
        content = clean_text(content)

        # Detect language
        language = detect_language(content)

        # Check if this is a series
        series_nav = novel_data.get('seriesNavData')
        series_id = series_nav.get('seriesId') if series_nav else None
        chapters = []

        if series_id:
            # Fetch entire series
            series_data = await self._fetch_series(series_id)
            for i, chapter_info in enumerate(series_data, 1):
                ch_data = await self._fetch_novel_data(chapter_info['id'])
                ch_content = self._process_pixiv_content(ch_data.get('content', ''))
                chapters.append(
                    Chapter(
                        number=i,
                        title=ch_data.get('title', f'Chapter {i}'),
                        content=clean_text(ch_content),
                        metadata={
                            "novel_id": chapter_info['id'],
                            "source_url": f"{self.BASE_URL}/novel/show.php?id={chapter_info['id']}",
                        },
                    )
                )
        else:
            # Single novel
            chapters.append(
                Chapter(
                    number=1,
                    title=title,
                    content=content,
                    metadata={
                        "novel_id": novel_id,
                        "source_url": url,
                    },
                )
            )

        return Novel(
            title=title,
            author=author,
            language=language,
            chapters=chapters,
            metadata={
                "source": "pixiv",
                "source_url": url,
                "tags": tag_names,
                "series_id": series_id,
            },
        )

    def _extract_novel_id(self, url: str) -> str | None:
        """Extract novel ID from URL."""
        # Pattern: /novel/show.php?id=12345 or /novel/series/12345
        patterns = [
            r'/novel/show\.php\?id=(\d+)',
            r'/novel/(\d+)',
            r'id=(\d+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)

        return None

    async def _fetch_novel_data(self, novel_id: str) -> dict:
        """Fetch novel data from Pixiv AJAX API."""
        api_url = f"{self.AJAX_URL}/novel/{novel_id}"

        headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        }

        response = await self.client.get(
            api_url,
            referer=f"{self.BASE_URL}/novel/show.php?id={novel_id}",
            extra_headers=headers,
        )

        data = response.json()

        if data.get('error'):
            raise ValueError(f"Pixiv API error: {data.get('message', 'Unknown error')}")

        return data.get('body', {})

    async def _fetch_series(self, series_id: str) -> list[dict]:
        """Fetch all novels in a series."""
        api_url = f"{self.AJAX_URL}/novel/series/{series_id}"

        headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        }

        response = await self.client.get(
            api_url,
            referer=f"{self.BASE_URL}/novel/series/{series_id}",
            extra_headers=headers,
        )

        data = response.json()

        if data.get('error'):
            return []

        # Get list of novels in series
        novels = []
        body = data.get('body', {})

        # Fetch content list
        content_url = f"{self.AJAX_URL}/novel/series_content/{series_id}"
        content_resp = await self.client.get(
            content_url,
            referer=api_url,
            extra_headers=headers,
        )
        content_data = content_resp.json()

        if not content_data.get('error'):
            series_contents = content_data.get('body', {}).get('seriesContents', [])
            for item in series_contents:
                novels.append({
                    'id': item.get('id'),
                    'title': item.get('title'),
                    'order': item.get('series', {}).get('order', 0),
                })

        # Sort by order
        novels.sort(key=lambda x: x.get('order', 0))

        return novels

    def _process_pixiv_content(self, content: str) -> str:
        """Process Pixiv novel content formatting.

        Pixiv uses special tags like [newpage], [chapter:title], etc.
        """
        # Replace Pixiv-specific tags
        content = re.sub(r'\[newpage\]', '\n\n---\n\n', content)
        content = re.sub(r'\[chapter:([^\]]+)\]', r'\n\n## \1\n\n', content)

        # Handle ruby text (furigana): [[rb:漢字 > かんじ]]
        content = re.sub(r'\[\[rb:([^>]+)\s*>\s*([^\]]+)\]\]', r'\1(\2)', content)

        # Handle jumps/links
        content = re.sub(r'\[\[jumpuri:([^\]]+)\s*>\s*([^\]]+)\]\]', r'\1', content)

        # Handle pixiv links
        content = re.sub(r'\[pixivimage:\d+\]', '', content)
        content = re.sub(r'\[uploadedimage:\d+\]', '', content)

        return content

    async def search_novels(
        self,
        query: str,
        max_results: int = 20,
        order: str = "date_d",  # date_d, date, popular_d
    ) -> list[dict]:
        """Search for novels on Pixiv.

        Args:
            query: Search query
            max_results: Maximum results to return
            order: Sort order

        Returns:
            List of novel info dicts
        """
        search_url = f"{self.AJAX_URL}/search/novels/{query}"
        params = f"?word={query}&order={order}&mode=all&p=1&s_mode=s_tag"

        headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        }

        response = await self.client.get(
            search_url + params,
            referer=f"{self.BASE_URL}/tags/{query}/novels",
            extra_headers=headers,
        )

        data = response.json()

        if data.get('error'):
            return []

        results = []
        novels = data.get('body', {}).get('novel', {}).get('data', [])

        for novel in novels[:max_results]:
            results.append({
                'id': novel.get('id'),
                'title': novel.get('title'),
                'author': novel.get('userName'),
                'url': f"{self.BASE_URL}/novel/show.php?id={novel.get('id')}",
                'tags': [t for t in novel.get('tags', [])],
                'text_count': novel.get('textCount', 0),
            })

        return results

    async def fetch_tag_novels(
        self,
        tag: str,
        max_results: int = 20,
        order: str = "popular_male_d",
    ) -> list[dict]:
        """Fetch popular novels by tag.

        Args:
            tag: Tag to search (e.g., "催眠", "洗脳")
            max_results: Maximum results to return
            order: Sort order (popular_male_d = popular among male users)

        Returns:
            List of novel info dicts with id, title, author, url, tags, text_count
        """
        from urllib.parse import quote

        # Use search API with tag mode
        encoded_tag = quote(tag, safe='')
        search_url = f"{self.AJAX_URL}/search/novels/{encoded_tag}"
        params = f"?word={encoded_tag}&order={order}&mode=all&p=1&s_mode=s_tag&work_lang=ja"

        headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        }

        response = await self.client.get(
            search_url + params,
            referer=f"{self.BASE_URL}/tags/{encoded_tag}/novels?order={order}",
            extra_headers=headers,
        )

        data = response.json()

        if data.get('error'):
            raise ValueError(f"Pixiv API error: {data.get('message', 'Unknown error')}")

        results = []
        novels = data.get('body', {}).get('novel', {}).get('data', [])

        for novel in novels[:max_results]:
            results.append({
                'id': novel.get('id'),
                'title': novel.get('title'),
                'author': novel.get('userName'),
                'url': f"{self.BASE_URL}/novel/show.php?id={novel.get('id')}",
                'tags': [t for t in novel.get('tags', [])],
                'text_count': novel.get('textCount', 0),
                'bookmark_count': novel.get('bookmarkCount', 0),
            })

        return results

    async def get_user_novels(self, user_id: str, max_results: int = 50) -> list[dict]:
        """Get all novels by a user.

        Args:
            user_id: Pixiv user ID
            max_results: Maximum results

        Returns:
            List of novel info dicts
        """
        api_url = f"{self.AJAX_URL}/user/{user_id}/profile/all"

        headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
        }

        response = await self.client.get(
            api_url,
            referer=f"{self.BASE_URL}/users/{user_id}",
            extra_headers=headers,
        )

        data = response.json()

        if data.get('error'):
            return []

        novel_ids = list(data.get('body', {}).get('novels', {}).keys())[:max_results]

        results = []
        for novel_id in novel_ids:
            try:
                novel_data = await self._fetch_novel_data(novel_id)
                results.append({
                    'id': novel_id,
                    'title': novel_data.get('title'),
                    'url': f"{self.BASE_URL}/novel/show.php?id={novel_id}",
                })
            except Exception:
                continue

        return results
