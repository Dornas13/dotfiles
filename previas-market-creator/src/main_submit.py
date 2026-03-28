"""Submit workflow: claim next pending proposal → submit via Playwright → update DB."""
from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime, timezone

from src.config import Config
from src.db.client import connect
from src.db.tracker import (
    check_circuit_breaker,
    claim_next_pending,
    log_run,
    record_circuit_event,
    record_submission,
)
from src.generator.models import MarketProposal, _parse_previas_date
from src.submitter.browser import BrowserManager
from src.submitter.form_filler import FormFiller
from src.utils.logging_setup import setup_logging
from src.utils.notify import alert_circuit_breaker, alert_login_failure


async def _run_submit() -> int:
    """Run one submission cycle. Returns exit code."""
    logger = logging.getLogger("previas.submit")
    started_at = datetime.now(timezone.utc).isoformat()

    config = Config.from_env()
    config.validate()
    conn = connect()

    # ── Check circuit breaker ──────────────────────────────────────────────
    if check_circuit_breaker(conn):
        logger.error("Circuit breaker is OPEN — aborting submission. Check GitHub Issues.")
        alert_circuit_breaker()
        log_run(conn, "submit", error="Circuit breaker open", started_at=started_at)
        return 1

    # ── Claim next pending proposal ────────────────────────────────────────
    claimed = claim_next_pending(conn)
    if not claimed:
        logger.info("No pending proposals in DB — nothing to submit")
        log_run(conn, "submit", submitted=0, started_at=started_at)
        return 0

    proposal_id = claimed.pop("id")
    logger.info(f"Claimed proposal {proposal_id}: {claimed.get('pergunta', '')[:60]}")

    # Reconstruct MarketProposal from DB dict
    try:
        proposal = MarketProposal(**claimed)
    except Exception as e:
        logger.error(f"Failed to reconstruct MarketProposal from DB: {e}")
        record_submission(conn, proposal_id, "failed", failure_reason=str(e))
        log_run(conn, "submit", failed=1, started_at=started_at)
        return 1

    # ── Submit via Playwright ──────────────────────────────────────────────
    browser = BrowserManager()
    form_filler = FormFiller(browser)

    try:
        await browser.launch()
        try:
            await browser.login()
        except Exception as e:
            logger.error(f"Login failed: {e}")
            alert_login_failure()
            record_submission(conn, proposal_id, "failed", failure_reason=f"login: {e}")
            record_circuit_event(conn, "dom_error")
            log_run(conn, "submit", failed=1, error=f"Login failed: {e}", started_at=started_at)
            return 1

        result = await form_filler.submit_market(proposal, proposal_id)

        # Record result
        record_submission(conn, proposal_id, result.status, result.failure_reason)

        if result.status == "submitted":
            record_circuit_event(conn, "success")
            logger.info(f"✓ Submitted: {proposal.pergunta[:60]}")
            log_run(conn, "submit", submitted=1, started_at=started_at)
            return 0

        elif result.status == "captcha_blocked":
            record_circuit_event(conn, "captcha")
            logger.warning(f"CAPTCHA blocked submission of {proposal_id}")
            log_run(conn, "submit", failed=1, error="captcha", started_at=started_at)
            return 1

        else:  # failed / dom_error
            error_type = "dom_error" if "dom_error" in (result.failure_reason or "") else "network_error"
            record_circuit_event(conn, error_type)
            # Re-check circuit breaker after recording
            if check_circuit_breaker(conn):
                logger.error("Circuit breaker tripped after this failure!")
                alert_circuit_breaker()
            log_run(conn, "submit", failed=1, error=result.failure_reason, started_at=started_at)
            return 1

    finally:
        await browser.close()


def main() -> None:
    setup_logging("submit")
    exit_code = asyncio.run(_run_submit())
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
