"""Brazilian RSS feeds collector — more reliable than pytrends."""
from __future__ import annotations

import logging
import re

import feedparser  # type: ignore

from src.collectors.base import BaseCollector
from src.generator.models import RawMarketIdea

logger = logging.getLogger(__name__)

RSS_FEEDS = [
    ("https://g1.globo.com/rss/g1/", "G1 Globo", "Outros"),
    ("https://ge.globo.com/rss/esportes/", "GE Esportes", "Esportes"),
    ("https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.atom", "Agência Brasil", "Politica"),
    ("https://g1.globo.com/economia/rss.xml", "G1 Economia", "Economia"),
]

# Keywords that suggest a headline has a future outcome (good for prediction markets)
FUTURE_KEYWORDS = [
    r"\belei\u00e7\u00e3o\b", r"\belei\u00e7\u00f5es\b", r"\bvota\u00e7\u00e3o\b",
    r"\bfinal\b", r"\bsemifinal\b", r"\bcampeonato\b", r"\bcopa\b",
    r"\bprevisto\b", r"\bprevis\u00e3o\b", r"\bdecis\u00e3o\b",
    r"\baplica\u00e7\u00e3o\b", r"\breunido\b", r"\bvai\b", r"\bdeve\b",
    r"\bpode\b", r"\bser\u00e1\b", r"\bjulgamento\b", r"\bvoto\b",
]
FUTURE_PATTERN = re.compile("|".join(FUTURE_KEYWORDS), re.IGNORECASE)


class RssBrCollector(BaseCollector):
    def collect(self) -> list[RawMarketIdea]:
        ideas = []
        for feed_url, feed_name, default_category in RSS_FEEDS:
            try:
                feed = feedparser.parse(
                    feed_url,
                    request_headers={
                        "User-Agent": "Mozilla/5.0 (compatible; PreviasBot/1.0)"
                    },
                )
                entries = feed.entries
                if not entries:
                    logger.warning(
                        f"RSS feed '{feed_name}' ({feed_url}) returned 0 items — "
                        "possible URL change or feed is down"
                    )
                    continue

                for entry in entries[:15]:
                    title = (entry.get("title") or "").strip()
                    summary = (entry.get("summary") or entry.get("description") or "").strip()
                    link = entry.get("link") or ""

                    if not title or len(title) < 10:
                        continue
                    if not FUTURE_PATTERN.search(title + " " + summary):
                        continue

                    ideas.append(
                        RawMarketIdea(
                            source="rss_br",
                            title=title,
                            description=summary[:500],
                            category=default_category,
                            source_url=link,
                            metadata={"feed_name": feed_name},
                        )
                    )

                logger.info(f"RSS '{feed_name}': {len([e for e in entries[:15]])} entries scanned")
            except Exception as e:
                logger.warning(f"RSS feed '{feed_name}' failed (non-fatal): {e}")

        logger.info(f"RssBrCollector: {len(ideas)} ideas collected")
        return ideas
