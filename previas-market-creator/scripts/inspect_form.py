"""
Prévias Form Inspector
======================
Run this script BEFORE implementing form_filler.py.
It will log in, navigate to the market creation form, and print all
form fields so you can map them to FORM_SELECTORS in form_filler.py.

Usage:
    PREVIAS_EMAIL=your@email.com PREVIAS_PASSWORD=yourpass HEADLESS=false python scripts/inspect_form.py

Output:
    - Prints all form fields to stdout
    - Saves page HTML to data/previas_form.html
    - Takes a screenshot to data/previas_form_screenshot.png
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from playwright.async_api import async_playwright

PREVIAS_BASE = "https://previas.com.br"
OUTPUT_DIR = Path("data")
OUTPUT_DIR.mkdir(exist_ok=True)


async def main() -> None:
    email = os.environ.get("PREVIAS_EMAIL")
    password = os.environ.get("PREVIAS_PASSWORD")
    if not email or not password:
        print("ERROR: Set PREVIAS_EMAIL and PREVIAS_PASSWORD env vars")
        sys.exit(1)

    headless = os.getenv("HEADLESS", "false").lower() != "false"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
            viewport={"width": 1280, "height": 900},
        )
        page = await context.new_page()

        # ── Step 1: Login ──────────────────────────────────────────────────
        print(f"\n[1] Navigating to {PREVIAS_BASE}/login ...")
        await page.goto(f"{PREVIAS_BASE}/login", wait_until="networkidle")
        await page.wait_for_timeout(2000)

        print(f"    Current URL: {page.url}")
        print(f"    Title: {await page.title()}")

        # Inspect login form
        print("\n[1.1] Login form fields:")
        await _inspect_form_fields(page)

        # Try to log in
        print("\n[1.2] Attempting login...")
        try:
            await page.fill('input[type="email"]', email)
            await page.wait_for_timeout(500)
            await page.fill('input[type="password"]', password)
            await page.wait_for_timeout(500)
            await page.click('button[type="submit"]')
            await page.wait_for_load_state("networkidle")
            await page.wait_for_timeout(2000)
            print(f"    After login URL: {page.url}")
        except Exception as e:
            print(f"    Login attempt failed: {e}")
            print("    (Try inspecting the login page manually)")

        # ── Step 2: Navigate to market creation ───────────────────────────
        create_urls = [
            f"{PREVIAS_BASE}/criar-mercado",
            f"{PREVIAS_BASE}/create",
            f"{PREVIAS_BASE}/mercados/novo",
            f"{PREVIAS_BASE}/market/create",
        ]

        for url in create_urls:
            print(f"\n[2] Trying create URL: {url}")
            try:
                await page.goto(url, wait_until="networkidle")
                await page.wait_for_timeout(2000)
                print(f"    Landed at: {page.url}")
                if "login" not in page.url.lower() and "404" not in page.url.lower():
                    print("    ✓ Found create page!")
                    break
            except Exception as e:
                print(f"    Failed: {e}")

        # ── Step 3: Inspect form ───────────────────────────────────────────
        print("\n[3] Form fields on create page:")
        fields = await _inspect_form_fields(page)

        # ── Step 4: Save outputs ───────────────────────────────────────────
        html_path = OUTPUT_DIR / "previas_form.html"
        html_path.write_text(await page.content(), encoding="utf-8")
        print(f"\n[4] Saved HTML to {html_path}")

        screenshot_path = OUTPUT_DIR / "previas_form_screenshot.png"
        await page.screenshot(path=str(screenshot_path), full_page=True)
        print(f"    Saved screenshot to {screenshot_path}")

        fields_path = OUTPUT_DIR / "previas_form_fields.json"
        fields_path.write_text(json.dumps(fields, indent=2, ensure_ascii=False))
        print(f"    Saved fields JSON to {fields_path}")

        print("\n[5] Summary of selectors to update in form_filler.py:")
        print("    ─" * 40)
        for field in fields:
            selector = _build_selector(field)
            print(f"    {field.get('name') or field.get('id') or '???'}: {selector}")

        await browser.close()

    print("\n✓ Inspection complete. Update src/submitter/FORM_MAP.md and form_filler.py")


async def _inspect_form_fields(page) -> list[dict]:
    """Extract all form-related elements and their attributes."""
    fields = await page.evaluate("""() => {
        const elements = document.querySelectorAll(
            'input, textarea, select, button[type="submit"]'
        );
        return Array.from(elements).map(el => ({
            tag: el.tagName.toLowerCase(),
            type: el.type || null,
            name: el.name || null,
            id: el.id || null,
            placeholder: el.placeholder || null,
            className: el.className || null,
            required: el.required || false,
            value: el.value || null,
            ariaLabel: el.getAttribute('aria-label') || null,
            dataTestId: el.getAttribute('data-testid') || null,
        }));
    }""")

    for f in fields:
        parts = [f"<{f['tag']}"]
        for attr in ["type", "name", "id", "placeholder", "ariaLabel", "dataTestId"]:
            if f.get(attr):
                parts.append(f"{attr}={f[attr]!r}")
        if f.get("required"):
            parts.append("required")
        print(f"  {'  '.join(parts)}>")

    return fields


def _build_selector(field: dict) -> str:
    """Build the most specific CSS selector for a field."""
    tag = field.get("tag", "input")
    if field.get("dataTestId"):
        return f"[data-testid='{field['dataTestId']}']"
    if field.get("id"):
        return f"#{field['id']}"
    if field.get("name"):
        return f"{tag}[name='{field['name']}']"
    if field.get("ariaLabel"):
        return f"{tag}[aria-label='{field['ariaLabel']}']"
    if field.get("type"):
        return f"{tag}[type='{field['type']}']"
    return tag


if __name__ == "__main__":
    asyncio.run(main())
