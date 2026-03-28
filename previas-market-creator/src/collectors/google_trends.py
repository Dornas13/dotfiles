"""Google Trends Brazil collector via pytrends (unofficial, non-fatal on failure)."""
from __future__ import annotations

import logging

from src.collectors.base import BaseCollector
from src.generator.models import RawMarketIdea

logger = logging.getLogger(__name__)

SPORTS_KEYWORDS = {"futebol", "copa", "campeonato", "brasileirão", "libertadores",
                   "nba", "formula", "tennis", "vôlei", "basquete"}
POLITICS_KEYWORDS = {"lula", "congresso", "senado", "eleição", "stf", "governo",
                     "presidente", "ministro", "câmara"}
ECONOMY_KEYWORDS = {"selic", "inflação", "ipca", "dólar", "pib", "real", "ibovespa",
                    "bolsa", "petrobras"}


def _guess_category(term: str) -> str:
    lower = term.lower()
    if any(k in lower for k in SPORTS_KEYWORDS):
        return "Esportes"
    if any(k in lower for k in POLITICS_KEYWORDS):
        return "Politica"
    if any(k in lower for k in ECONOMY_KEYWORDS):
        return "Economia"
    return "Outros"


class GoogleTrendsCollector(BaseCollector):
    def collect(self) -> list[RawMarketIdea]:
        try:
            return self._fetch()
        except Exception as e:
            logger.warning(f"GoogleTrendsCollector failed (non-fatal): {e}")
            return []

    def _fetch(self) -> list[RawMarketIdea]:
        from pytrends.request import TrendReq  # type: ignore

        pt = TrendReq(hl="pt-BR", tz=-180, timeout=(10, 20))
        trends_df = pt.trending_searches(pn="brazil")

        ideas = []
        for term in trends_df[0].tolist()[:20]:
            if not isinstance(term, str) or len(term) < 3:
                continue
            ideas.append(
                RawMarketIdea(
                    source="google_trends",
                    title=term,
                    description=f"Trending no Google Brasil: {term}",
                    category=_guess_category(term),
                    source_url=f"https://trends.google.com.br/trends/explore?geo=BR&q={term}",
                    metadata={"trend_term": term},
                )
            )

        logger.info(f"GoogleTrendsCollector: {len(ideas)} ideas collected")
        return ideas
