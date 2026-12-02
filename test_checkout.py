import asyncio
import json
from datetime import datetime

from playwright.async_api import async_playwright

from ai_helper import heal_selector, verify_visual_state

STORE_URL = "https://www.saucedemo.com"  # public demo store
LOG_FILE = "heal_log.jsonl"


def log_heal(old_selector, new_selector, description, page_url, decision):
    """Write one line per heal so a human can review the history later."""
    entry = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "page": page_url,
        "element": description,
        "old_selector": old_selector,
        "ai_suggested": new_selector,
        "decision": decision,
    }
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


async def smart_click(page, selector, description):
    # 1. Try the normal selector first
    try:
        await page.click(selector, timeout=3000)
        return
    except Exception:
        print(f"[Warning] Selector '{selector}' failed. Asking AI to heal it...")

    # 2. Ask the AI for a new selector
    html = await page.content()
    new_selector = heal_selector(html, selector, description)

    # 3. Safety check: does the AI's selector exist on the page?
    try:
        match_count = await page.locator(new_selector).count()
    except Exception:
        match_count = 0

    if match_count == 0:
        log_heal(selector, new_selector, description, page.url, "rejected-no-match")
        raise Exception(f"AI suggested '{new_selector}' but it matches nothing on the page.")

    # 4. Show the human what the AI picked (outline it in the browser)
    try:
        await page.locator(new_selector).first.highlight()
    except Exception:
        pass

    print("\n=== SELF-HEAL REVIEW ===")
    print(f"Element wanted : {description}")
    print(f"Old selector   : {selector}")
    print(f"AI suggests    : {new_selector}")
    print(f"Matches on page: {match_count} element(s)")
    answer = await asyncio.to_thread(input, "Use this selector? [y/N]: ")

    # 5. Log the decision and act on it
    if answer.strip().lower() == "y":
        log_heal(selector, new_selector, description, page.url, "approved")
        await page.locator(new_selector).first.click()
    else:
        log_heal(selector, new_selector, description, page.url, "rejected")
        raise Exception("Heal rejected by reviewer. Test stopped.")


async def main():
    async with async_playwright() as p:
        print("1. Opening demo store...")
        browser = await p.chromium.launch(headless=False, channel="chrome")
        page = await browser.new_page()
        await page.goto(STORE_URL)

        print("2. Typing credentials...")
        await page.fill("#user-name", "standard_user")
        await page.fill("#password", "secret_sauce")

        print("3. Clicking login with an intentionally BROKEN selector...")
        await smart_click(
            page,
            selector="#broken-login-btn-123",
            description="The main Login submit button on the sign-in form",
        )
        await page.wait_for_timeout(1500)

        await page.wait_for_timeout(1500)

        print("4. Taking screenshot for AI visual verification...")
        screenshot_bytes = await page.screenshot()
        with open("debug_screenshot.png", "wb") as f:
            f.write(screenshot_bytes)
        is_logged_in = verify_visual_state(
            screenshot_bytes,
            expectation="A product catalog page showing backpacks and shopping cart icon",
        )
        assert is_logged_in, "Visual AI check failed: Products page did not load!"

        print("\n✅ SUCCESS! Test passed using AI Self-Healing & Visual Verification!")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
