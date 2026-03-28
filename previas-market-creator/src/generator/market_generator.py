"""Claude API market proposal generator."""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone, timedelta

import anthropic
from pydantic import ValidationError
from tenacity import retry, stop_after_attempt, wait_exponential

from src.generator.models import MarketProposal, RawMarketIdea
from src.generator.prompts import build_system_prompt, build_user_prompt

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-sonnet-4-5-20251001"
BATCH_SIZE = 8  # ideas per Claude call


class MarketGenerator:
    def __init__(self) -> None:
        self.client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self.model = os.getenv("CLAUDE_MODEL", DEFAULT_MODEL)

    def generate(
        self, ideas: list[RawMarketIdea], target_count: int
    ) -> list[MarketProposal]:
        """Generate market proposals from raw ideas via Claude API.

        Sends ideas in batches. Requests ~25% more than target to account for
        validation failures.
        """
        if not ideas:
            logger.warning("No ideas to generate from")
            return []

        buffered_target = int(target_count * 1.25) + 2
        proposals: list[MarketProposal] = []
        ideas_dicts = [self._idea_to_dict(i) for i in ideas]

        # Process in batches
        for batch_start in range(0, len(ideas_dicts), BATCH_SIZE):
            if len(proposals) >= buffered_target:
                break
            batch = ideas_dicts[batch_start : batch_start + BATCH_SIZE]
            remaining = buffered_target - len(proposals)
            batch_proposals = self._call_claude(batch, min(remaining, len(batch) * 2))
            proposals.extend(batch_proposals)

        logger.info(f"MarketGenerator: {len(proposals)} valid proposals generated")
        return proposals[:target_count]

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=5, max=45))
    def _call_claude(self, ideas: list[dict], target: int) -> list[MarketProposal]:
        """Call Claude API and parse the response into MarketProposal objects."""
        response = self.client.messages.create(
            model=self.model,
            max_tokens=8192,
            system=build_system_prompt(),
            messages=[
                {"role": "user", "content": build_user_prompt(ideas, target)}
            ],
        )
        raw_text = response.content[0].text
        return self._parse_proposals(raw_text)

    def _parse_proposals(self, text: str) -> list[MarketProposal]:
        """Parse Claude's output into validated MarketProposal objects."""
        proposals = []
        # Split on the separator
        blocks = re.split(r"={50,}", text)

        for block in blocks:
            block = block.strip()
            if not block or "Pergunta:" not in block:
                continue
            try:
                proposal = self._parse_block(block)
                if proposal:
                    proposals.append(proposal)
            except ValidationError as e:
                logger.debug(f"Validation failed for block: {e.error_count()} errors")
            except Exception as e:
                logger.debug(f"Parse error: {e}")

        return proposals

    def _parse_block(self, block: str) -> MarketProposal | None:  # noqa: C901
        """Extract fields from a single proposal block."""
        def _extract(pattern: str, text: str, flags: int = 0) -> str:
            m = re.search(pattern, text, re.DOTALL | flags)
            return m.group(1).strip() if m else ""

        source_label = _extract(r"Fonte:\s*(.+)", block)
        pergunta = _extract(r"Pergunta:\s*\n\s*(.+?)(?=\n\s*\n|\n\s+Contexto)", block)
        if not pergunta:
            pergunta = _extract(r"Pergunta:\s*(.+)", block)

        contexto = _extract(r"Contexto:\s*\n(.*?)(?=\n\s*Regras de Resolu)", block)
        contexto = re.sub(r"^\s+", "", contexto, flags=re.MULTILINE).strip()

        regras_block = _extract(r"Regras de Resolu[çc][aã]o:\s*\n(.*?)(?=\n\s*Fonte de Verifica)", block)
        regras = []
        for line in regras_block.split("\n"):
            line = re.sub(r"^\s*[-•]\s*", "", line).strip()
            if line and len(line) >= 20:
                regras.append(line)

        fonte = _extract(r"Fonte de Verifica[çc][aã]o:\s*\n?\s*(.+?)(?=\n\s*Categoria)", block)
        categoria = _extract(r"Categoria:\s*(.+)", block)
        data_verif = _extract(r"Data de verifica[çc][aã]o:\s*(.+)", block)
        data_fecha = _extract(r"Data fechamento captac[aã]o:\s*(.+)", block)

        opcoes_block = _extract(r"Opcoes:\s*\n(.*?)(?=\n\s*---|\Z)", block)
        opcoes = []
        for line in opcoes_block.split("\n"):
            line = re.sub(r"^\s*[A-Z]\)\s*", "", line).strip()
            if line:
                opcoes.append(line)
        if not opcoes:
            opcoes = ["Sim", "Não"]

        # Polymarket metadata
        polymarket_data = None
        if "--- Polymarket ---" in block:
            odds = _extract(r"Odds:\s*(.+)", block)
            volume = _extract(r"Volume:\s*(.+)", block)
            pm_url = _extract(r"URL:\s*(https?://\S+)", block)
            polymarket_data = {"odds": odds, "volume": volume, "url": pm_url}

        if not all([pergunta, contexto, regras, fonte, categoria, data_verif, data_fecha]):
            return None

        # Auto-compute fechamento if missing or same as verificacao
        if not data_fecha or data_fecha == data_verif:
            try:
                from src.generator.models import _parse_previas_date
                dv = _parse_previas_date(data_verif)
                df = dv - timedelta(days=1)
                data_fecha = df.strftime("%d/%m/%Y, %H:%M")
            except Exception:
                pass

        return MarketProposal(
            source_label=source_label or "Original",
            pergunta=pergunta,
            contexto=contexto,
            regras_resolucao=regras,
            fonte_verificacao=fonte,
            categoria=categoria,  # type: ignore
            data_verificacao=data_verif,
            data_fechamento=data_fecha,
            opcoes=opcoes,
            polymarket_data=polymarket_data,
        )

    @staticmethod
    def _idea_to_dict(idea: RawMarketIdea) -> dict:
        return {
            "title": idea.title,
            "source": idea.source,
            "category": idea.category,
            "description": idea.description[:400],
            "metadata": idea.metadata,
        }
