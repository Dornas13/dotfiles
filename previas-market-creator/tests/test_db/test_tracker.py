"""Tests for deduplication and circuit breaker logic."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Use sqlite3 directly for tests (libsql-experimental may not be installed)
from src.db.tracker import (
    check_circuit_breaker,
    normalize_pergunta,
    record_circuit_event,
    is_duplicate,
    save_proposals,
)


def make_conn():
    """Create an in-memory SQLite connection with the schema applied."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    schema = (Path(__file__).parent.parent.parent / "src" / "db" / "migrations" / "001_initial.sql").read_text()
    for stmt in schema.split(";"):
        stmt = stmt.strip()
        if stmt and not stmt.startswith("--"):
            try:
                conn.execute(stmt)
            except Exception:
                pass
    conn.commit()
    return conn


def future_date(days: int = 60) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def sample_proposal(
    pergunta: str = "O Brasil vai ganhar a Copa do Mundo em 2026?",
    categoria: str = "Esportes",
    polymarket_id: str | None = None,
) -> dict:
    return {
        "pergunta": pergunta,
        "categoria": categoria,
        "source_label": "Test",
        "contexto": "Context text here.",
        "regras_resolucao": ["Sim se ganhar", "Não se não ganhar", "Empate conta como Não"],
        "fonte_verificacao": "https://cbf.com.br",
        "data_verificacao": future_date(90),
        "data_fechamento": future_date(89),
        "opcoes": ["Sim", "Não"],
        "polymarket_data": {"polymarket_id": polymarket_id} if polymarket_id else None,
    }


class TestNormalizePergunta:
    def test_lowercase(self):
        assert normalize_pergunta("BRASIL") == "brasil"

    def test_strips_punctuation(self):
        assert normalize_pergunta("O Brasil vai?") == "o brasil vai"

    def test_strips_accents(self):
        result = normalize_pergunta("eleição")
        assert result == "eleicao"

    def test_whitespace_normalization(self):
        assert normalize_pergunta("  a  b  ") == "a  b"


class TestIsDuplicate:
    def test_polymarket_id_exact(self):
        conn = make_conn()
        save_proposals(conn, [sample_proposal(polymarket_id="pm123")])
        conn.commit()
        assert is_duplicate(conn, sample_proposal(polymarket_id="pm123"))

    def test_exact_question_match(self):
        conn = make_conn()
        save_proposals(conn, [sample_proposal()])
        conn.commit()
        assert is_duplicate(conn, sample_proposal())

    def test_different_question_not_duplicate(self):
        conn = make_conn()
        save_proposals(conn, [sample_proposal()])
        conn.commit()
        other = sample_proposal(pergunta="O Flamengo vai ser campeão brasileiro em 2026?")
        assert not is_duplicate(conn, other)

    def test_fuzzy_match_duplicate(self):
        conn = make_conn()
        save_proposals(conn, [sample_proposal()])
        conn.commit()
        # Very similar question
        similar = sample_proposal(
            pergunta="O Brasil vai ganhar a Copa do Mundo de 2026?"
        )
        assert is_duplicate(conn, similar)

    def test_empty_db_not_duplicate(self):
        conn = make_conn()
        assert not is_duplicate(conn, sample_proposal())


class TestCircuitBreaker:
    def test_breaker_open_on_three_dom_errors(self):
        conn = make_conn()
        record_circuit_event(conn, "dom_error")
        record_circuit_event(conn, "dom_error")
        record_circuit_event(conn, "dom_error")
        conn.commit()
        assert check_circuit_breaker(conn)

    def test_breaker_closed_with_fewer_errors(self):
        conn = make_conn()
        record_circuit_event(conn, "dom_error")
        record_circuit_event(conn, "dom_error")
        conn.commit()
        assert not check_circuit_breaker(conn)

    def test_breaker_reset_by_success(self):
        conn = make_conn()
        record_circuit_event(conn, "dom_error")
        record_circuit_event(conn, "dom_error")
        record_circuit_event(conn, "success")  # resets sequence
        conn.commit()
        assert not check_circuit_breaker(conn)

    def test_breaker_mixed_error_types(self):
        conn = make_conn()
        record_circuit_event(conn, "dom_error")
        record_circuit_event(conn, "captcha")  # different type
        record_circuit_event(conn, "dom_error")
        conn.commit()
        # Not all 3 are dom_error, so breaker should not open
        assert not check_circuit_breaker(conn)

    def test_breaker_empty_db(self):
        conn = make_conn()
        assert not check_circuit_breaker(conn)
