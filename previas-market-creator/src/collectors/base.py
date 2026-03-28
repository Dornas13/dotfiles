"""Abstract base class for all market idea collectors."""
from __future__ import annotations

from abc import ABC, abstractmethod

from src.generator.models import RawMarketIdea


class BaseCollector(ABC):
    """Each collector fetches raw market ideas from a specific source."""

    @abstractmethod
    def collect(self) -> list[RawMarketIdea]:
        """Return a list of raw market ideas. Must never raise — log and return []."""
        ...
