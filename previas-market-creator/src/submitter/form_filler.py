"""Maps MarketProposal fields to the Prévias web form.

⚠️  IMPORTANT: The selectors below are PLACEHOLDERS.
    Run `scripts/inspect_form.py` to discover the real selectors
    and update FORM_SELECTORS accordingly.
    Document findings in src/submitter/FORM_MAP.md
"""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from playwright.async_api import Page

from src.generator.models import MarketProposal
from src.submitter import human_patterns as hp
from src.submitter.browser import BrowserManager

logger = logging.getLogger(__name__)

PREVIAS_CREATE_URL = "https://previas.com.br/criar-mercado"

# ─────────────────────────────────────────────────────────────────────────────
# UPDATE THESE after running scripts/inspect_form.py
# ─────────────────────────────────────────────────────────────────────────────
FORM_SELECTORS = {
    "pergunta": "input[name='question'], textarea[name='question']",
    "contexto": "textarea[name='description'], textarea[name='context']",
    "categoria": "select[name='category']",
    "data_verificacao": "input[name='endDate'], input[name='resolution_date']",
    "data_fechamento": "input[name='closeDate'], input[name='close_date']",
    "opcao_sim": "input[value='Sim']",
    "opcao_nao": "input[value='Não']",
    "submit": "button[type='submit']",
    # Prévias-specific: "Oferta Privada" radio or dropdown
    "tipo_oferta": "select[name='offerType'], input[value='Oferta Privada']",
    # Resolution rules (may be a textarea or dynamic list)
    "regras": "textarea[name='rules'], textarea[name='resolution_rules']",
    # Verification URL
    "fonte": "input[name='sourceUrl'], input[name='verification_url']",
}
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class SubmissionResult:
    status: str  # submitted / failed / captcha_blocked / dom_error
    failure_reason: str | None = None
    screenshot_path: str | None = None


class FormFiller:
    def __init__(self, browser: BrowserManager) -> None:
        self.browser = browser
        self.screenshots_dir = Path("screenshots")
        self.screenshots_dir.mkdir(exist_ok=True)
        self.dry_run = os.getenv("DRY_RUN", "false").lower() == "true"

    async def submit_market(
        self, proposal: MarketProposal, proposal_id: str
    ) -> SubmissionResult:
        """Fill and submit the Prévias market creation form."""
        page = self.browser.page

        if self.dry_run:
            logger.info(f"[DRY RUN] Would submit: {proposal.pergunta[:80]}")
            return SubmissionResult(status="submitted")

        try:
            return await self._fill_and_submit(page, proposal, proposal_id)
        except Exception as e:
            error_str = str(e)
            screenshot = await self._screenshot(page, f"error_{proposal_id}")

            if "captcha" in error_str.lower() or "cf-challenge" in error_str.lower():
                logger.warning(f"CAPTCHA detected for proposal {proposal_id}")
                return SubmissionResult(
                    status="captcha_blocked",
                    failure_reason="CAPTCHA detected",
                    screenshot_path=screenshot,
                )
            elif "TimeoutError" in type(e).__name__ or "selector" in error_str.lower():
                logger.error(f"DOM error for proposal {proposal_id}: {e}")
                return SubmissionResult(
                    status="failed",
                    failure_reason=f"dom_error: {error_str[:200]}",
                    screenshot_path=screenshot,
                )
            else:
                logger.error(f"Submission failed for {proposal_id}: {e}")
                return SubmissionResult(
                    status="failed",
                    failure_reason=error_str[:200],
                    screenshot_path=screenshot,
                )

    async def _fill_and_submit(
        self, page: Page, proposal: MarketProposal, proposal_id: str
    ) -> SubmissionResult:
        logger.info(f"Navigating to market creation form")
        await page.goto(PREVIAS_CREATE_URL, wait_until="networkidle")
        await hp.random_delay(2.0, 4.0)

        # Check for CAPTCHA immediately after navigation
        if await self._captcha_detected(page):
            return SubmissionResult(status="captcha_blocked", failure_reason="CAPTCHA on page load")

        # Tipo de Oferta
        await self._try_set_field(page, "tipo_oferta", "Oferta Privada")
        await hp.inter_field_pause()

        # Pergunta
        await hp.scroll_to_element(page, FORM_SELECTORS["pergunta"])
        await hp.human_type(page, FORM_SELECTORS["pergunta"], proposal.pergunta)
        await hp.inter_field_pause()

        # Contexto
        await hp.scroll_to_element(page, FORM_SELECTORS["contexto"])
        await hp.human_type(page, FORM_SELECTORS["contexto"], proposal.contexto)
        await hp.inter_field_pause()

        # Regras de resolução
        regras_text = "\n".join(f"- {r}" for r in proposal.regras_resolucao)
        await self._try_set_field(page, "regras", regras_text, use_type=True)
        await hp.inter_field_pause()

        # Fonte de verificação
        await self._try_set_field(
            page, "fonte", str(proposal.fonte_verificacao), use_type=True
        )
        await hp.inter_field_pause()

        # Categoria
        await self._try_select(page, "categoria", proposal.categoria)
        await hp.inter_field_pause()

        # Datas
        await self._try_set_field(
            page, "data_verificacao", proposal.format_date(proposal.data_verificacao)
        )
        await hp.inter_field_pause()
        await self._try_set_field(
            page, "data_fechamento", proposal.format_date(proposal.data_fechamento)
        )
        await hp.inter_field_pause()

        # Opções
        await self._set_options(page, proposal.opcoes)
        await hp.inter_field_pause()

        # Take screenshot before submitting
        screenshot = await self._screenshot(page, f"before_submit_{proposal_id}")
        logger.info(f"Pre-submit screenshot: {screenshot}")

        # Final review pause
        await hp.pre_submit_pause()
        await hp.idle_behavior(page)

        # Submit
        await hp.human_click(page, FORM_SELECTORS["submit"])
        await page.wait_for_load_state("networkidle")
        await hp.random_delay(1.5, 3.0)

        # Verify success
        success = await self._verify_success(page)
        if success:
            logger.info(f"Market submitted successfully: {proposal.pergunta[:60]}")
            return SubmissionResult(status="submitted", screenshot_path=screenshot)
        else:
            failure_screenshot = await self._screenshot(page, f"failure_{proposal_id}")
            return SubmissionResult(
                status="failed",
                failure_reason="Success verification failed",
                screenshot_path=failure_screenshot,
            )

    async def _try_set_field(
        self, page: Page, field_key: str, value: str, use_type: bool = False
    ) -> None:
        """Best-effort field fill — logs warning if selector not found."""
        selector = FORM_SELECTORS.get(field_key, "")
        if not selector:
            return
        try:
            if use_type:
                await hp.human_type(page, selector, value)
            else:
                await hp.human_type(page, selector, value)
        except Exception as e:
            logger.warning(f"Could not fill field '{field_key}': {e}")

    async def _try_select(self, page: Page, field_key: str, value: str) -> None:
        selector = FORM_SELECTORS.get(field_key, "")
        if not selector:
            return
        try:
            await hp.human_select(page, selector, value)
        except Exception as e:
            logger.warning(f"Could not select field '{field_key}'={value}: {e}")

    async def _set_options(self, page: Page, opcoes: list[str]) -> None:
        """Click the appropriate option checkboxes/radio buttons."""
        # For binary markets, Sim/Não are usually pre-filled — just verify
        if len(opcoes) == 2 and opcoes == ["Sim", "Não"]:
            return  # Default binary options — no action needed typically
        # Multi-outcome: to be implemented after form inspection
        logger.debug(f"Options: {opcoes}")

    async def _captcha_detected(self, page: Page) -> bool:
        """Heuristic CAPTCHA detection."""
        try:
            content = await page.content()
            return any(
                indicator in content.lower()
                for indicator in ["cf-challenge", "hcaptcha", "recaptcha", "turnstile"]
            )
        except Exception:
            return False

    async def _verify_success(self, page: Page) -> bool:
        """Check if submission succeeded (heuristic — update after inspection)."""
        try:
            # Look for success indicators: URL change, success message, etc.
            url = page.url
            content = await page.content()
            return (
                "/criar-mercado" not in url
                or "sucesso" in content.lower()
                or "criado" in content.lower()
                or "publicado" in content.lower()
            )
        except Exception:
            return False

    async def _screenshot(self, page: Page, name: str) -> str:
        path = str(self.screenshots_dir / f"{name}.png")
        try:
            await page.screenshot(path=path, full_page=False)
        except Exception as e:
            logger.debug(f"Screenshot failed: {e}")
        return path
