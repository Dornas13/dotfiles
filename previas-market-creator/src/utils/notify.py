"""GitHub Issue notifications for critical failures."""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

import httpx

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"


def _repo() -> str | None:
    """Return owner/repo from GITHUB_REPOSITORY env var (set by GH Actions)."""
    return os.getenv("GITHUB_REPOSITORY")


def create_issue(title: str, body: str) -> bool:
    """Create a GitHub Issue to alert on critical failure. Returns True on success."""
    repo = _repo()
    token = os.getenv("GITHUB_TOKEN")

    if not repo or not token:
        logger.warning("GitHub Issue notification skipped: GITHUB_REPOSITORY or GITHUB_TOKEN not set")
        return False

    try:
        with httpx.Client(timeout=15) as client:
            resp = client.post(
                f"{GITHUB_API}/repos/{repo}/issues",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                json={
                    "title": title,
                    "body": body,
                    "labels": ["alert", "automated"],
                },
            )
            resp.raise_for_status()
            issue_url = resp.json().get("html_url", "")
            logger.warning(f"Alert issue created: {issue_url}")
            return True
    except Exception as e:
        logger.error(f"Failed to create GitHub Issue: {e}")
        return False


def alert_circuit_breaker(consecutive_errors: int = 3) -> None:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    create_issue(
        title=f"[Prévias] Circuit breaker ativado — {timestamp}",
        body=(
            f"## 🔴 Circuit Breaker Ativado\n\n"
            f"**{consecutive_errors} DOM errors consecutivos** foram detectados no submitter.\n\n"
            f"**Ação necessária:** Verificar se o formulário da Prévias mudou.\n\n"
            f"- Rode `make inspect` com `HEADLESS=false` para inspecionar o form\n"
            f"- Atualize os seletores em `src/submitter/form_filler.py`\n"
            f"- Atualize `src/submitter/FORM_MAP.md`\n\n"
            f"_Gerado automaticamente em {timestamp}_"
        ),
    )


def alert_zero_generated() -> None:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    create_issue(
        title=f"[Prévias] 0 mercados gerados — {timestamp}",
        body=(
            f"## ⚠️ Nenhum mercado gerado hoje\n\n"
            f"O workflow `generate.yml` rodou mas não gerou nenhuma proposta válida.\n\n"
            f"**Possíveis causas:**\n"
            f"- Todas as fontes de dados falharam\n"
            f"- Claude API retornou propostas que não passaram na validação Pydantic\n"
            f"- Todas as ideias foram filtradas como duplicatas\n\n"
            f"Verifique os logs do GitHub Actions para detalhes.\n\n"
            f"_Gerado automaticamente em {timestamp}_"
        ),
    )


def alert_login_failure() -> None:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    create_issue(
        title=f"[Prévias] Falha no login — {timestamp}",
        body=(
            f"## 🔐 Login na Prévias falhou\n\n"
            f"O submitter não conseguiu fazer login em `previas.com.br`.\n\n"
            f"**Possíveis causas:**\n"
            f"- Credenciais incorretas (verificar Secrets: `PREVIAS_EMAIL`, `PREVIAS_PASSWORD`)\n"
            f"- CAPTCHA no login\n"
            f"- Conta bloqueada ou sessão expirada\n\n"
            f"_Gerado automaticamente em {timestamp}_"
        ),
    )
