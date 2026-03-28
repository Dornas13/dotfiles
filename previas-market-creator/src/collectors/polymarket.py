"""Polymarket Gamma API collector — fetches top-volume markets."""
from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from src.collectors.base import BaseCollector
from src.generator.models import RawMarketIdea

logger = logging.getLogger(__name__)

GAMMA_API_BASE = "https://gamma-api.polymarket.com"

CATEGORY_MAP = {
    "politics": "Politica",
    "economics": "Economia",
    "sports": "Esportes",
    "crypto": "Economia",
    "technology": "Tecnologia",
    "entertainment": "Entretenimento",
    "science": "Tecnologia",
    "world": "Geopolitica",
    "geopolitics": "Geopolitica",
    "business": "Economia",
}

# Markets resolving too soon (< 30 days) or too far out (> 2 years) are skipped
MIN_DAYS_AHEAD = 30
MAX_DAYS_AHEAD = 730

# Minimum 24h volume to be worth replicating
MIN_VOLUME_24H = 5_000


class PolymarketCollector(BaseCollector):
    def __init__(self, limit: int = 60) -> None:
        self.limit = limit

    def collect(self) -> list[RawMarketIdea]:
        try:
            return self._fetch()
        except Exception as e:
            logger.warning(f"PolymarketCollector failed: {e}")
            return []

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=3, max=30))
    def _fetch(self) -> list[RawMarketIdea]:
        with httpx.Client(timeout=30) as client:
            resp = client.get(
                f"{GAMMA_API_BASE}/markets",
                params={
                    "active": "true",
                    "closed": "false",
                    "limit": self.limit,
                    "order": "volume24hr",
                    "ascending": "false",
                },
            )
            resp.raise_for_status()
            markets = resp.json()

        ideas = []
        now = datetime.now(timezone.utc)

        for market in markets:
            try:
                idea = self._parse_market(market, now)
                if idea:
                    ideas.append(idea)
            except Exception as e:
                logger.debug(f"Skipping Polymarket market: {e}")

        logger.info(f"PolymarketCollector: {len(ideas)} ideas collected")
        return ideas

    def _parse_market(self, market: dict, now: datetime) -> RawMarketIdea | None:
        question = market.get("question", "").strip()
        if not question:
            return None

        # Filter by resolution date
        end_date_str = market.get("endDate") or market.get("end_date_iso")
        if end_date_str:
            try:
                end_date = datetime.fromisoformat(end_date_str.replace("Z", "+00:00"))
                days_ahead = (end_date - now).days
                if days_ahead < MIN_DAYS_AHEAD or days_ahead > MAX_DAYS_AHEAD:
                    return None
            except ValueError:
                pass

        # Filter by volume
        volume_24h = float(market.get("volume24hr") or 0)
        if volume_24h < MIN_VOLUME_24H:
            return None

        volume_total = float(market.get("volume") or 0)
        category_raw = (market.get("category") or "").lower()
        category = CATEGORY_MAP.get(category_raw, "Outros")

        # Parse odds from outcomePrices
        odds_str = ""
        outcome_prices = market.get("outcomePrices")
        outcomes = market.get("outcomes")
        if outcome_prices and outcomes:
            try:
                prices = [float(p) for p in outcome_prices] if isinstance(outcome_prices, list) else []
                labels = outcomes if isinstance(outcomes, list) else []
                odds_str = " / ".join(
                    f"{lbl}: {price * 100:.0f}%"
                    for lbl, price in zip(labels, prices)
                )
            except (ValueError, TypeError):
                pass

        slug = market.get("slug", "")
        url = f"https://polymarket.com/event/{slug}" if slug else ""
        polymarket_id = str(market.get("id") or market.get("conditionId") or "")

        volume_label = (
            f"${volume_total / 1_000_000:.1f}M"
            if volume_total >= 1_000_000
            else f"${volume_total / 1_000:.0f}K"
        )

        return RawMarketIdea(
            source="polymarket",
            title=question,
            description=market.get("description") or "",
            category=category,
            source_url=url,
            metadata={
                "polymarket_id": polymarket_id,
                "volume": volume_total,
                "volume_24h": volume_24h,
                "volume_label": volume_label,
                "odds": odds_str,
                "end_date": end_date_str or "",
                "url": url,
            },
        )
