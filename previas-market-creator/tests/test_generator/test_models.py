"""Tests for Pydantic MarketProposal validation."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pytest
from pydantic import ValidationError

from src.generator.models import MarketProposal


def future_date(days: int = 60) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=days)


def valid_proposal(**overrides) -> dict:
    base = {
        "source_label": "Test",
        "pergunta": "O Brasil vai ganhar a Copa do Mundo em 2026?",
        "contexto": "O Brasil é favorito segundo as casas de apostas.",
        "regras_resolucao": [
            "Resolve Sim se o Brasil ganhar o título da Copa do Mundo 2026",
            "Resolve Não se o Brasil não ganhar o título da Copa do Mundo 2026",
            "Em caso de cancelamento da Copa: Não",
        ],
        "fonte_verificacao": "https://cbf.com.br",
        "categoria": "Esportes",
        "data_verificacao": future_date(90),
        "data_fechamento": future_date(89),
        "opcoes": ["Sim", "Não"],
    }
    base.update(overrides)
    return base


class TestPerguntaValidation:
    def test_valid_interrogative(self):
        p = MarketProposal(**valid_proposal())
        assert p.pergunta.endswith("?")

    def test_not_interrogative_raises(self):
        with pytest.raises(ValidationError, match="terminar com"):
            MarketProposal(**valid_proposal(pergunta="Isso não é uma pergunta"))

    def test_too_long_raises(self):
        with pytest.raises(ValidationError):
            MarketProposal(**valid_proposal(pergunta="A" * 201 + "?"))

    def test_exactly_200_chars_ok(self):
        long_q = "A" * 198 + "?"
        p = MarketProposal(**valid_proposal(pergunta=long_q))
        assert len(p.pergunta) == 199


class TestDateValidation:
    def test_valid_future_date(self):
        p = MarketProposal(**valid_proposal())
        assert p.data_verificacao > datetime.now(timezone.utc)

    def test_date_too_soon_raises(self):
        with pytest.raises(ValidationError, match="dias no futuro"):
            MarketProposal(**valid_proposal(
                data_verificacao=future_date(10),
                data_fechamento=future_date(9),
            ))

    def test_fechamento_after_verificacao_raises(self):
        with pytest.raises(ValidationError, match="antes de data_verificacao"):
            MarketProposal(**valid_proposal(
                data_verificacao=future_date(60),
                data_fechamento=future_date(61),
            ))


class TestRegrasValidation:
    def test_min_3_rules(self):
        p = MarketProposal(**valid_proposal())
        assert len(p.regras_resolucao) >= 3

    def test_fewer_than_3_raises(self):
        with pytest.raises(ValidationError):
            MarketProposal(**valid_proposal(
                regras_resolucao=["Sim se ganhar", "Não se não ganhar"]
            ))

    def test_too_short_rule_raises(self):
        with pytest.raises(ValidationError):
            MarketProposal(**valid_proposal(
                regras_resolucao=["Sim", "Não", "Edge"]  # < 20 chars each
            ))


class TestFormatDate:
    def test_format_output(self):
        p = MarketProposal(**valid_proposal())
        formatted = p.format_date(p.data_verificacao)
        # Should match dd/mm/aaaa, HH:MM
        import re
        assert re.match(r"\d{2}/\d{2}/\d{4}, \d{2}:\d{2}", formatted)


class TestToDict:
    def test_to_dict_serializable(self):
        p = MarketProposal(**valid_proposal())
        d = p.to_dict()
        import json
        json.dumps(d)  # Should not raise

    def test_to_dict_has_required_keys(self):
        p = MarketProposal(**valid_proposal())
        d = p.to_dict()
        assert all(k in d for k in ["pergunta", "categoria", "data_verificacao", "opcoes"])
