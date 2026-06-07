"""
agmarknet_options_scraper.py
Extracts every available option from the Commodity Group and Commodity
dropdowns on https://agmarknet.gov.in/daily-price-and-arrival-report

Usage:
    pip install playwright
    playwright install firefox
    python agmarknet_options_scraper.py

Output:
    agmarknet_options.json
    {
        "scraped_at": "...",
        "commodity_groups": ["Beverage", "Cereals", ...],
        "commodities": {
            "Beverage":  ["Coffee", "Tea", ...],
            "Cereals":   ["Bajra", "Jowar", ...],
            ...
        }
    }
"""

import re
import json
from datetime import datetime
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


BASE_URL    = "https://agmarknet.gov.in/daily-price-and-arrival-report"
LABEL_PRICE = "Price/Arrivals*"
LABEL_CG    = "Commodity Group*"
LABEL_COM   = "Commodity*"

# How long (ms) to wait after a dropdown closes before re-opening it.
# 300 ms was too short for the first group — the panel animation wasn't done.
CLOSE_SETTLE_MS = 700


# ── helpers ────────────────────────────────────────────────────────────────

def _get_wrapper(page, exact_label: str):
    """Return the wrapper div for a dropdown by its EXACT floating label."""
    return (
        page.locator("div.relative.w-full")
        .filter(has=page.locator(f"label:text-is('{exact_label}')"))
        .first
    )


def _reset_focus(page):
    """
    Click a neutral area of the page to force blur on any focused dropdown
    trigger. This is critical — without it, re-clicking the same trigger
    that was just closed with Escape is ignored by the browser.
    """
    # Click the page heading/title area (safe, non-interactive)
    page.locator("h1, header, body").first.click()
    page.wait_for_timeout(250)


def _wait_for_search_visible(page) -> bool:
    """
    Wait until the Search… input is visible (dropdown fully open).
    Returns False if it never appears (dropdown has no search box).
    """
    try:
        page.locator("input[placeholder='Search...']").last.wait_for(
            state="visible", timeout=5_000
        )
        return True
    except PlaywrightTimeout:
        return False


def _wait_for_dropdown_closed(page):
    """
    Block until NO Search… input is visible on the page.
    """
    try:
        page.locator("input[placeholder='Search...']").last.wait_for(
            state="hidden", timeout=3_000
        )
    except PlaywrightTimeout:
        pass
    page.wait_for_timeout(400)


def _get_active_panel(page, search_input):
    """
    Return the floating panel locator scoped to the active search input.
    """
    return (
        page.locator("div")
        .filter(has=search_input)
        .filter(has=page.locator("span.truncate"))
        .last
    )


def _open_dropdown(page, exact_label: str, max_retries: int = 3):
    """
    Open dropdown robustly. Clicks neutral area first to reset focus,
    then clicks trigger. Retries if search box doesn't appear.
    Returns the wrapper and trigger for further use.
    """
    wrapper = _get_wrapper(page, exact_label)
    trigger = wrapper.locator("div.peer").first

    # Guard: disabled dropdown
    if "cursor-not-allowed" in (trigger.get_attribute("class") or ""):
        raise RuntimeError(f"'{exact_label}' is disabled — cannot open")

    for attempt in range(max_retries):
        # Critical: blur anything focused, close any stale panel
        _reset_focus(page)
        page.keyboard.press("Escape")
        _wait_for_dropdown_closed(page)

        # Now open fresh
        trigger.click()
        page.wait_for_timeout(400)

        if _wait_for_search_visible(page):
            return wrapper, trigger

        print(f"   ⚠️  Open attempt {attempt + 1}/{max_retries} failed for '{exact_label}'")

    raise RuntimeError(f"Failed to open '{exact_label}' after {max_retries} attempts")


def _read_all_options(page, exact_label: str) -> list[str]:
    """
    Open the dropdown for `exact_label`, clear the search filter so ALL
    options are visible, collect them, then close cleanly.
    """
    wrapper, trigger = _open_dropdown(page, exact_label)

    search_input = page.locator("input[placeholder='Search...']").last

    # Clear any lingering filter so every option appears
    search_input.fill("")
    page.wait_for_timeout(500)

    panel   = _get_active_panel(page, search_input)
    spans   = panel.locator("span.truncate").all()
    options = sorted({s.inner_text().strip() for s in spans if s.inner_text().strip()})

    # Close and reset focus before returning
    page.keyboard.press("Escape")
    _reset_focus(page)
    _wait_for_dropdown_closed(page)

    return options


def _select_commodity_group(page, group_name: str):
    """
    Select `group_name` in the Commodity Group dropdown.
    Waits for the Commodity dropdown to re-populate after selection.
    """
    wrapper, trigger = _open_dropdown(page, LABEL_CG)

    search_input = page.locator("input[placeholder='Search...']").last
    search_input.fill("")
    search_input.type(group_name, delay=60)
    page.wait_for_timeout(700)

    panel   = _get_active_panel(page, search_input)
    pattern = re.compile(r"^\s*" + re.escape(group_name) + r"\s*$", re.IGNORECASE)
    option  = panel.locator("span.truncate").filter(has_text=pattern).first
    option.wait_for(state="visible", timeout=8_000)
    option.click()

    # Reset focus and wait for the Commodity dropdown to re-populate
    _reset_focus(page)
    _wait_for_dropdown_closed(page)
    page.wait_for_timeout(500)

# ── main ───────────────────────────────────────────────────────────────────

def scrape_options(headless: bool = True) -> dict:
    result = {
        "scraped_at":       datetime.now().isoformat(timespec="seconds"),
        "commodity_groups": [],
        "commodities":      {},
    }

    with sync_playwright() as pw:
        browser = pw.firefox.launch(headless=headless, slow_mo=50)
        page    = browser.new_page(viewport={"width": 1920, "height": 1080})

        page.goto(BASE_URL, wait_until="networkidle", timeout=60_000)
        print(f"✅ Page loaded: {page.title()}")
        page.wait_for_selector(f"label:text-is('{LABEL_PRICE}')", timeout=15_000)

                # ── Step 1: set Price/Arrivals = "Price" ──
        print("💰  Activating dropdowns (Price/Arrivals = Price) …")
        wrapper = _get_wrapper(page, LABEL_PRICE)
        trigger = wrapper.locator("div.peer").first
        trigger.click()
        page.wait_for_timeout(400)

        # Price/Arrivals has no search box — click the option span directly
        panel = (
            page.locator("div")
            .filter(has=wrapper)
            .filter(has=page.locator("span.truncate:visible"))
            .last
        )
        panel.locator("span.truncate").filter(has_text="Price").first.click()

        _reset_focus(page)   # ← add this
        _wait_for_dropdown_closed(page)
        print("   ✓ Done\n")
        
        # ── Step 2: read ALL Commodity Groups ─────────────────────────────
        print("📦  Reading Commodity Groups …")
        groups = _read_all_options(page, LABEL_CG)
        result["commodity_groups"] = groups
        print(f"   ✓ {len(groups)} groups: {groups}\n")

        # ── Step 3: for every group, select it then read its Commodities ──
        print("🌾  Reading Commodities per group …")
        for i, group in enumerate(groups, 1):
            print(f"   [{i:>2}/{len(groups)}] {group} …", end=" ", flush=True)
            try:
                _select_commodity_group(page, group)
                commodities = _read_all_options(page, LABEL_COM)
                result["commodities"][group] = commodities
                print(f"{len(commodities)} commodities")
            except Exception as exc:
                print(f"❌ {exc}")
                result["commodities"][group] = []
                # Make sure no panel is left open before next iteration
                page.keyboard.press("Escape")
                _wait_for_dropdown_closed(page)

        browser.close()

    return result


def save(data: dict, filename: str | None = None) -> str:
    if not filename:
        filename = f"agmarknet_options_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(filename, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    print(f"\n💾  Saved → {filename}")
    return filename


# ======================================================================
if __name__ == "__main__":
    data = scrape_options(headless=True)

    print("\n══════════ SUMMARY ══════════")
    for g in data["commodity_groups"]:
        coms = data["commodities"].get(g, [])
        print(f"  {g} ({len(coms)}): {', '.join(coms[:5])}{'…' if len(coms) > 5 else ''}")

    save(data, "agmarknet_options.json")