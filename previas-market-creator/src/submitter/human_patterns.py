"""Human-like typing, mouse, and page behavior for Playwright."""
from __future__ import annotations

import asyncio
import random

from playwright.async_api import Page


# Typing parameters
TYPING_MEAN_MS = 90
TYPING_STD_MS = 30
TYPING_MIN_MS = 40
TYPING_MAX_MS = 200
TYPO_RATE = 0.04  # 4% chance of a typo per character

# Mouse / click parameters
HOVER_MIN_MS = 100
HOVER_MAX_MS = 300

# Field-to-field pauses (ms)
INTER_FIELD_MIN = 1000
INTER_FIELD_MAX = 4000

# Pre-submit "review" pause (ms)
PRE_SUBMIT_MIN = 3000
PRE_SUBMIT_MAX = 8000


def _gauss_delay(mean_ms: float = TYPING_MEAN_MS, std_ms: float = TYPING_STD_MS) -> float:
    """Return a normally-distributed delay clamped to [min, max]."""
    delay = random.gauss(mean_ms, std_ms)
    return max(TYPING_MIN_MS, min(TYPING_MAX_MS, delay)) / 1000


async def random_delay(min_s: float = 0.5, max_s: float = 2.0) -> None:
    """Sleep for a random duration."""
    await asyncio.sleep(random.uniform(min_s, max_s))


async def inter_field_pause() -> None:
    """Pause between form fields to simulate reading/thinking."""
    await asyncio.sleep(random.uniform(INTER_FIELD_MIN, INTER_FIELD_MAX) / 1000)


async def pre_submit_pause() -> None:
    """Longer pause before clicking submit — simulates reviewing the form."""
    await asyncio.sleep(random.uniform(PRE_SUBMIT_MIN, PRE_SUBMIT_MAX) / 1000)


# Adjacent key map for typo simulation
ADJACENT_KEYS: dict[str, str] = {
    "a": "sqzwx", "b": "vghn", "c": "xdfv", "d": "erfcs", "e": "wrsdf",
    "f": "rtdgv", "g": "ytfhb", "h": "yugjn", "i": "ujko", "j": "uikhm",
    "k": "iojln", "l": "opk", "m": "njk", "n": "bhjm", "o": "iklp",
    "p": "ol", "q": "wa", "r": "etdf", "s": "awedxz", "t": "ryfg",
    "u": "yhji", "v": "cfgb", "w": "qase", "x": "zsdc", "y": "tugh",
    "z": "asx",
}


async def human_type(page: Page, selector: str, text: str) -> None:
    """Type text into a field with human-like delays and occasional typos."""
    element = page.locator(selector)
    await element.click()
    await random_delay(0.2, 0.5)

    for char in text:
        # Occasional typo
        if char.lower() in ADJACENT_KEYS and random.random() < TYPO_RATE:
            wrong_char = random.choice(ADJACENT_KEYS[char.lower()])
            await page.keyboard.type(wrong_char, delay=_gauss_delay() * 1000)
            await asyncio.sleep(random.uniform(0.15, 0.4))
            await page.keyboard.press("Backspace")
            await asyncio.sleep(random.uniform(0.05, 0.15))

        await page.keyboard.type(char, delay=_gauss_delay() * 1000)

        # Extra pause at word boundaries
        if char == " ":
            await asyncio.sleep(random.uniform(0.05, 0.2))

    await random_delay(0.1, 0.3)


async def human_click(page: Page, selector: str) -> None:
    """Move to element with a hover pause, then click."""
    element = page.locator(selector)
    await element.hover()
    await asyncio.sleep(random.uniform(HOVER_MIN_MS, HOVER_MAX_MS) / 1000)
    await element.click()
    await random_delay(0.1, 0.3)


async def human_select(page: Page, selector: str, value: str) -> None:
    """Select a dropdown option with a pause."""
    await human_click(page, selector)
    await random_delay(0.3, 0.7)
    await page.select_option(selector, value=value)
    await random_delay(0.2, 0.5)


async def scroll_to_element(page: Page, selector: str) -> None:
    """Scroll element into view naturally."""
    await page.locator(selector).scroll_into_view_if_needed()
    await random_delay(0.3, 0.8)


async def idle_behavior(page: Page) -> None:
    """Random idle action: move mouse or scroll slightly."""
    action = random.choice(["mouse_move", "scroll", "nothing"])
    if action == "mouse_move":
        x = random.randint(200, 1000)
        y = random.randint(200, 600)
        await page.mouse.move(x, y)
    elif action == "scroll":
        await page.mouse.wheel(0, random.randint(-100, 100))
    await random_delay(0.2, 0.8)
