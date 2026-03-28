"""Generate workflow: collect ideas → generate proposals → save to Turso DB."""
from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone

from src.config import Config
from src.collectors.google_trends import GoogleTrendsCollector
from src.collectors.polymarket import PolymarketCollector
from src.collectors.rss_br import RssBrCollector
from src.collectors.sports_news import SportsNewsCollector
from src.db.client import connect
from src.db.tracker import get_pending_count, log_run, save_proposals
from src.generator.market_generator import MarketGenerator
from src.utils.logging_setup import setup_logging
from src.utils.notify import alert_zero_generated


def main() -> None:
    logger = setup_logging("generate")
    started_at = datetime.now(timezone.utc).isoformat()

    try:
        config = Config.from_env()
        config.validate()
    except ValueError as e:
        logger.error(f"Config error: {e}")
        sys.exit(1)

    conn = connect()
    generated_count = 0

    try:
        # ── Phase 1: Collect raw ideas ──────────────────────────────────────
        logger.info("Phase 1: Collecting ideas from all sources")
        collectors = [
            PolymarketCollector(),
            RssBrCollector(),
            GoogleTrendsCollector(),
            SportsNewsCollector(),
        ]

        all_ideas = []
        for collector in collectors:
            try:
                ideas = collector.collect()
                all_ideas.extend(ideas)
                logger.info(f"{collector.__class__.__name__}: {len(ideas)} ideas")
            except Exception as e:
                logger.error(f"{collector.__class__.__name__} crashed: {e}")

        logger.info(f"Total ideas collected: {len(all_ideas)}")

        if not all_ideas:
            logger.error("No ideas collected from any source")
            alert_zero_generated()
            log_run(conn, "generate", error="No ideas collected", started_at=started_at)
            sys.exit(1)

        # ── Phase 2: Generate proposals via Claude ─────────────────────────
        logger.info("Phase 2: Generating market proposals via Claude API")
        target = config.markets_per_day
        # Buffer: generate 25% more to account for dedup/validation losses
        buffered_target = int(target * 1.25) + 3

        generator = MarketGenerator()
        proposals = generator.generate(all_ideas, buffered_target)

        if not proposals:
            logger.error("Generator returned no valid proposals")
            alert_zero_generated()
            log_run(conn, "generate", error="No proposals generated", started_at=started_at)
            sys.exit(1)

        logger.info(f"Generated {len(proposals)} valid proposals")

        # ── Phase 3: Save to DB (dedup checked inside) ─────────────────────
        logger.info("Phase 3: Saving proposals to Turso DB")
        proposals_dicts = [p.to_dict() for p in proposals]
        generated_count = save_proposals(conn, proposals_dicts)
        logger.info(f"Saved {generated_count} new proposals to DB")

        pending = get_pending_count(conn)
        logger.info(f"Total pending proposals in DB: {pending}")

        if generated_count == 0:
            logger.warning("All proposals were duplicates — nothing new saved")
            alert_zero_generated()

        log_run(conn, "generate", generated=generated_count, started_at=started_at)
        logger.info("Generate workflow completed successfully")

    except Exception as e:
        logger.exception(f"Generate workflow failed: {e}")
        log_run(conn, "generate", error=str(e), started_at=started_at)
        sys.exit(1)


if __name__ == "__main__":
    main()
