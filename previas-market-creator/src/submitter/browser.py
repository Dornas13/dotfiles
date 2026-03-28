"""Playwright browser manager with human-like anti-detection configuration."""
from __future__ import annotations

import logging
import os
import random

from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright

from src.submitter import human_patterns as hp

logger = logging.getLogger(__name__)

VIEWPORT_POOL = [
    {"width": 1920, "height": 1080},
    {"width": 1366, "height": 768},
    {"width": 1536, "height": 864},
    {"width": 1440, "height": 900},
]

USER_AGENT_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]

PREVIAS_BASE_URL = "https://previas.com.br"


class BrowserManager:
    def __init__(self) -> None:
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self.headless = os.getenv("HEADLESS", "true").lower() != "false"

    async def launch(self) -> None:
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-infobars",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ],
        )
        self._context = await self._browser.new_context(
            viewport=random.choice(VIEWPORT_POOL),
            user_agent=random.choice(USER_AGENT_POOL),
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
            extra_http_headers={
                "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7"
            },
        )
        # Patch navigator properties to remove automation fingerprint
        await self._context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'languages', {
                get: () => ['pt-BR', 'pt', 'en-US', 'en']
            });
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5]
            });
            window.chrome = {runtime: {}};
        """)
        self._page = await self._context.new_page()
        logger.info("Browser launched")

    async def login(self) -> None:
        """Log into Prévias with email/password."""
        email = os.environ["PREVIAS_EMAIL"]
        password = os.environ["PREVIAS_PASSWORD"]
        page = self.page

        logger.info("Navigating to Prévias login")
        await page.goto(f"{PREVIAS_BASE_URL}/login", wait_until="networkidle")
        await hp.random_delay(1.5, 3.0)

        # NOTE: selectors below are placeholders — update after running inspect_form.py
        await hp.human_type(page, 'input[type="email"]', email)
        await hp.inter_field_pause()
        await hp.human_type(page, 'input[type="password"]', password)
        await hp.random_delay(0.5, 1.5)
        await hp.human_click(page, 'button[type="submit"]')
        await page.wait_for_load_state("networkidle")
        await hp.random_delay(1.0, 2.5)

        if not await self.is_logged_in():
            raise RuntimeError("Login failed — check credentials or selector")
        logger.info("Login successful")

    async def is_logged_in(self) -> bool:
        """Heuristic: check if we're NOT on the login page."""
        return "/login" not in self.page.url

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError("Browser not launched. Call launch() first.")
        return self._page

    async def close(self) -> None:
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        logger.info("Browser closed")
