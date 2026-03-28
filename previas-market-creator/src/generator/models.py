"""Pydantic v2 models for market ideas and proposals."""
from __future__ import annotations

import os
from datetime import datetime, timezone, timedelta
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)


# ── Raw ideas collected from external sources ──────────────────────────────────

class RawMarketIdea(BaseModel):
    source: Literal["polymarket", "google_trends", "sports_news", "rss_br"]
    title: str
    description: str
    category: str
    source_url: str | None = None
    metadata: dict = Field(default_factory=dict)


# ── Validated market proposal (template-ready) ────────────────────────────────

VALID_CATEGORIES = Literal[
    "Politica", "Economia", "Esportes", "Tecnologia",
    "Entretenimento", "Geopolitica", "Outros"
]


class MarketProposal(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    source_label: str = Field(
        description="e.g. 'Polymarket vol $5M' / 'Trending Brasil' / 'Original'"
    )
    pergunta: str = Field(max_length=200, description="Pergunta em PT-BR, max 200 chars")
    contexto: str = Field(description="3-6 linhas com dados concretos")
    regras_resolucao: list[Annotated[str, Field(min_length=20)]] = Field(
        min_length=3,
        description="At least 3 rules: Sim criteria, Não criteria, edge cases",
    )
    fonte_verificacao: HttpUrl = Field(description="URL do site oficial de verificação")
    categoria: VALID_CATEGORIES
    data_verificacao: datetime = Field(description="When the market resolves")
    data_fechamento: datetime = Field(description="When betting closes (1 day before verificacao)")
    opcoes: list[str] = Field(min_length=2, description="['Sim', 'Não'] or multi-outcome")
    polymarket_data: dict | None = None

    @field_validator("pergunta")
    @classmethod
    def must_be_interrogative(cls, v: str) -> str:
        if not v.strip().endswith("?"):
            raise ValueError("Pergunta deve terminar com '?'")
        return v

    @field_validator("data_verificacao", mode="before")
    @classmethod
    def parse_and_validate_date(cls, v: str | datetime) -> datetime:
        if isinstance(v, str):
            v = _parse_previas_date(v)
        min_days = int(os.getenv("PREVIAS_MIN_RESOLUTION_DAYS", "30"))
        threshold = datetime.now(timezone.utc) + timedelta(days=min_days)
        if v.tzinfo is None:
            from zoneinfo import ZoneInfo
            v = v.replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
        if v < threshold:
            raise ValueError(
                f"data_verificacao deve ser pelo menos {min_days} dias no futuro"
            )
        return v

    @field_validator("data_fechamento", mode="before")
    @classmethod
    def parse_fechamento(cls, v: str | datetime) -> datetime:
        if isinstance(v, str):
            v = _parse_previas_date(v)
        if v.tzinfo is None:
            from zoneinfo import ZoneInfo
            v = v.replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
        return v

    @model_validator(mode="after")
    def fechamento_must_precede_verificacao(self) -> MarketProposal:
        if self.data_fechamento >= self.data_verificacao:
            raise ValueError("data_fechamento deve ser antes de data_verificacao")
        return self

    def format_date(self, dt: datetime) -> str:
        """Format datetime in Prévias format: dd/mm/aaaa, HH:MM"""
        return dt.strftime("%d/%m/%Y, %H:%M")

    def to_template(self, index: int, total: int) -> str:
        """Render proposal in the exact Prévias template format."""
        lines = [
            "=" * 60,
            f" PROPOSTA {index}/{total}",
            f" Fonte: {self.source_label}",
            "=" * 60,
            "",
            "  Tipo de Oferta: Oferta Privada",
            "",
            "  Pergunta:",
            f"    {self.pergunta}",
            "",
            "  Contexto:",
        ]
        for line in self.contexto.strip().split("\n"):
            lines.append(f"    {line.strip()}")
        lines += [
            "",
            "  Regras de Resolução:",
        ]
        for rule in self.regras_resolucao:
            lines.append(f"    - {rule}")
        lines += [
            "",
            "  Fonte de Verificacao:",
            f"    {self.fonte_verificacao}",
            "",
            f"  Categoria: {self.categoria}",
            "",
            f"  Data de verificacao: {self.format_date(self.data_verificacao)}",
            f"  Data fechamento captacao: {self.format_date(self.data_fechamento)}",
            "",
            "  Opcoes:",
        ]
        for i, opt in enumerate(self.opcoes):
            lines.append(f"    {chr(65 + i)}) {opt}")
        if self.polymarket_data:
            pd = self.polymarket_data
            lines += [
                "",
                "  --- Polymarket ---",
                f"  Odds: {pd.get('odds', 'N/A')}",
                f"  Volume: ${pd.get('volume', 0):,.0f}",
                f"  URL: {pd.get('url', '')}",
            ]
        lines += ["", "=" * 60]
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """Serialize to dict for DB storage."""
        return {
            "source_label": self.source_label,
            "pergunta": self.pergunta,
            "contexto": self.contexto,
            "regras_resolucao": self.regras_resolucao,
            "fonte_verificacao": str(self.fonte_verificacao),
            "categoria": self.categoria,
            "data_verificacao": self.data_verificacao.isoformat(),
            "data_fechamento": self.data_fechamento.isoformat(),
            "opcoes": self.opcoes,
            "polymarket_data": self.polymarket_data,
        }


def _parse_previas_date(s: str) -> datetime:
    """Parse dd/mm/aaaa, HH:MM or ISO format."""
    s = s.strip()
    for fmt in ("%d/%m/%Y, %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    # Try ISO fromisoformat as last resort
    return datetime.fromisoformat(s)
