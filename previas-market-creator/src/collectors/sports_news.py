"""Brazilian sports news scraper via httpx + BeautifulSoup."""
from __future__ import annotations

import logging

import httpx
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from src.collectors.base import BaseCollector
from src.generator.models import RawMarketIdea

logger = logging.getLogger(__name__)

SPORTS_SOURCES = [
    {
        "name": "GE Futebol",
        "url": "https://ge.globo.com/futebol/",
        "headline_selector": "a.feed-post-link",
    },
    {
        "name": "ESPN Brasil",
        "url": "https://www.espn.com.br/futebol/",
        "headline_selector": "a.AnchorLink",
    },
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
}


class SportsNewsCollector(BaseCollector):
    def collect(self) -> list[RawMarketIdea]:
        ideas = []
        for source in SPORTS_SOURCES:
            try:
                items = self._scrape(source)
                ideas.extend(items)
            except Exception as e:
                logger.warning(f"SportsNewsCollector '{source['name']}' failed (non-fatal): {e}")
        logger.info(f"SportsNewsCollector: {len(ideas)} ideas collected")
        return ideas

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=2, max=10))
    def _scrape(self, source: dict) -> list[RawMarketIdea]:
        with httpx.Client(timeout=20, headers=HEADERS, follow_redirects=True) as client:
            resp = client.get(source["url"])
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        ideas = []

        for tag in soup.select(source["headline_selector"])[:12]:
            title = tag.get_text(strip=True)
            href = tag.get("href", "")
            if not title or len(title) < 10:
                continue
            if not href.startswith("http"):
                href = ""

            ideas.append(
                RawMarketIdea(
                    source="sports_news",
                    title=title,
                    description=f"Notícia esportiva: {title}",
                    category="Esportes",
                    source_url=href or source["url"],
                    metadata={"source_name": source["name"]},
                )
            )

        return ideas
