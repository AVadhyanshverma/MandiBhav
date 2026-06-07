"""
agmarknet_scraper.py
Scrapes daily price/arrival data from https://agmarknet.gov.in/daily-price-and-arrival-report

Install:
    pip install playwright
    playwright install firefox

Run:
    python agmarknet_scraper.py
"""

import re
import json
from datetime import datetime
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


# Raised when the site returns "No data available" for the chosen filters
class NoDataError(Exception):
    pass


class AgmarknetScraper:
    BASE_URL = "https://agmarknet.gov.in/daily-price-and-arrival-report"

    # Exact label strings as they appear in the HTML (asterisk included).
    # Using :text-is() (exact) instead of :text() (substring) so that
    # "Commodity*" never accidentally matches "Commodity Group*".
    LABEL_PRICE     = "Price/Arrivals*"
    LABEL_CG        = "Commodity Group*"
    LABEL_COMMODITY = "Commodity*"
    LABEL_STATE     = "State*"

    # CSS selector for the "No data available" banner
    NO_DATA_SEL = "div.bg-yellow-50.text-yellow-800"

    def __init__(self, headless: bool = True, slow_mo: int = 50):
        self.headless = headless
        self.slow_mo = slow_mo
        self.playwright = None
        self.browser = None
        self.page = None

    # ------------------------------------------------------------------
    # Browser lifecycle
    # ------------------------------------------------------------------

    def start(self):
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.firefox.launch(
            headless=self.headless,
            slow_mo=self.slow_mo,
        )
        self.page = self.browser.new_page(viewport={"width": 1920, "height": 1080})
        self.page.goto(self.BASE_URL, wait_until="networkidle", timeout=60_000)
        print(f"✅ Page loaded: {self.page.title()}")
        self.page.wait_for_selector(
            f"label:text-is('{self.LABEL_PRICE}')", timeout=15_000
        )

    def close(self):
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
        print("🔒 Browser closed")

    # ------------------------------------------------------------------
    # Core dropdown helper
    # ------------------------------------------------------------------

    def _get_wrapper(self, exact_label: str):
        return (
            self.page.locator("div.relative.w-full")
            .filter(has=self.page.locator(f"label:text-is('{exact_label}')"))
            .first
        )

    def _select_from_dropdown(
        self, exact_label: str, value: str, use_search: bool = True
    ):
        # 1. Open
        wrapper = self._get_wrapper(exact_label)
        wrapper.locator("div.peer").first.click()
        self.page.wait_for_timeout(400)

        # 2. Detect search box
        search_input = self.page.locator("input[placeholder='Search...']").last
        has_search = False
        if use_search:
            try:
                search_input.wait_for(state="visible", timeout=4_000)
                has_search = True
            except PlaywrightTimeout:
                pass

        # 3. Type to filter
        if has_search:
            search_input.fill("")
            search_input.type(value, delay=60)
            self.page.wait_for_timeout(700)

        # 4. Resolve the floating panel — scoped to the active search input
        if has_search:
            panel = (
                self.page.locator("div")
                .filter(has=search_input)
                .filter(has=self.page.locator("span.truncate"))
                .last
            )
        else:
            panel = (
                self.page.locator("div")
                .filter(has=wrapper)
                .filter(has=self.page.locator("span.truncate:visible"))
                .last
            )

        # 5. Click the matching option inside that panel
        pattern = re.compile(r"^\s*" + re.escape(value) + r"\s*$", re.IGNORECASE)
        option = panel.locator("span.truncate").filter(has_text=pattern).first
        option.wait_for(state="visible", timeout=8_000)
        option.click()
        self.page.wait_for_timeout(400)

        # 6. Safety dismiss
        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(300)

    def _select_all_states(self):
        wrapper = self._get_wrapper(self.LABEL_STATE)
        wrapper.locator("div.peer").first.click()
        self.page.wait_for_timeout(400)

        panel = (
            self.page.locator("div")
            .filter(has=self.page.locator("span:text-is('All States')"))
            .last
        )
        checkbox = panel.locator("div.w-5.h-5").first
        if checkbox.count() and checkbox.is_visible():
            checkbox.click()
        else:
            panel.locator("div.flex.items-center").first.click()

        self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(300)

    # ------------------------------------------------------------------
    # Public filter setters
    # ------------------------------------------------------------------

    def select_price_arrivals(self, value: str = "Price"):
        print(f"💰  Price/Arrivals → {value}")
        self._select_from_dropdown(self.LABEL_PRICE, value, use_search=False)
        print(f"   ✓ '{value}'")

    def select_commodity_group(self, group_name: str):
        print(f"📦  Commodity Group → {group_name}")
        self._select_from_dropdown(self.LABEL_CG, group_name, use_search=True)
        self.page.wait_for_timeout(800)
        print(f"   ✓ '{group_name}'")

    def select_commodity(self, commodity_name: str):
        print(f"🌾  Commodity → {commodity_name}")
        self._select_from_dropdown(self.LABEL_COMMODITY, commodity_name, use_search=True)
        print(f"   ✓ '{commodity_name}'")

    def select_all_states(self):
        print("🗺️  State → All States")
        self._select_all_states()
        print("   ✓ All States selected")

    # ------------------------------------------------------------------
    # Data extraction
    # ------------------------------------------------------------------

    def click_go(self):
        """
        Submit filters and wait for EITHER a results table OR the
        'No data available' banner — whichever appears first.

        Raises NoDataError if the site says there is nothing to show.
        """
        print("🚀  Clicking Go …")
        self.page.locator("button[aria-label='Apply filters and fetch data']").click()

        # Race: table success  vs  no-data banner  vs  timeout
        try:
            self.page.wait_for_selector(
                f"table.min-w-full, {self.NO_DATA_SEL}",
                timeout=30_000,
            )
        except PlaywrightTimeout:
            raise TimeoutError(
                "Neither a results table nor a 'No data' banner appeared within 30 s."
            )

        # Check which one won the race
        if self.page.locator(self.NO_DATA_SEL).is_visible():
            banner_text = self.page.locator(self.NO_DATA_SEL).inner_text().strip()
            raise NoDataError(f'Site returned no data: "{banner_text}"')

        self.page.wait_for_timeout(1_000)
        print("   ✓ Table loaded")

    def _set_max_rows_per_page(self):
        select = self.page.locator("select#itemsPerPage")
        try:
            select.wait_for(state="visible", timeout=8_000)
        except PlaywrightTimeout:
            print("   ⚠️  itemsPerPage not found — skipping")
            return
        options = select.locator("option").all()
        values = [
            int(o.get_attribute("value"))
            for o in options
            if (o.get_attribute("value") or "").isdigit()
        ]
        if values:
            select.select_option(str(max(values)))
            self.page.wait_for_timeout(1_500)
            print(f"   ✓ Rows per page: {max(values)}")

    def _parse_headers(self) -> list[str]:
        thead = self.page.locator("table.min-w-full thead").first
        rows = thead.locator("tr").all()
        header_row = rows[-1] if rows else thead.locator("tr").first
        return [th.inner_text().strip() for th in header_row.locator("th").all()]

    def _parse_current_page(self, headers: list[str]) -> list[dict]:
        rows = self.page.locator("table.min-w-full tbody tr").all()
        data = []
        for row in rows:
            cells = row.locator("td").all()
            if not cells:
                continue
            data.append({
                headers[i]: cells[i].inner_text().strip()
                for i in range(min(len(headers), len(cells)))
            })
        return data

    def _go_to_next_page(self) -> bool:
        try:
            # Agmarknet uses a button with title="Next page" (case-sensitive) or inner text ">"
            next_btn_locator = self.page.locator(
                "button[title='Next page'], "
                "button[title='Next Page'], "
                "button[title*='Next' i], "
                "button[aria-label*='Next' i], "
                "button:has-text('›')"
            ).first

            if not next_btn_locator.is_visible():
                return False
                
            # If the button exists but has the disabled attribute, we are on the last page.
            if next_btn_locator.get_attribute("disabled") is not None:
                return False
                
            # Filter to ensure we only click an enabled button. 
            # If the filter yields no elements (meaning it's disabled), we catch it via timeout or count.
            enabled_btn = next_btn_locator.filter(has_not=self.page.locator("[disabled]"))
            
            if enabled_btn.count() == 0:
                return False
                
            # Click and wait for the table to refresh (network activity to settle)
            enabled_btn.click(timeout=3000)
            self.page.wait_for_timeout(2000) # Give it 2s to start the request
            try:
                # Wait for any loading spinners to disappear, or just wait a bit longer
                self.page.wait_for_load_state("networkidle", timeout=10000)
            except PlaywrightTimeout:
                pass # If networkidle times out, just proceed and try to read the table anyway
                
            return True
        except Exception as e:
            print(f"   ⚠️  Failed to navigate to next page: {e}")
            return False

    def extract_all_data(self) -> list[dict]:
        self._set_max_rows_per_page()
        headers = self._parse_headers()
        print(f"📊  Columns: {headers}")
        all_data: list[dict] = []
        page_num = 1
        while True:
            print(f"   📄 Page {page_num} …", end=" ", flush=True)
            rows = self._parse_current_page(headers)
            all_data.extend(rows)
            print(f"{len(rows)} rows")
            if not self._go_to_next_page():
                break
            page_num += 1
        print(f"✅  Total records: {len(all_data)}")
        return all_data

    # ------------------------------------------------------------------
    # High-level API
    # ------------------------------------------------------------------

    def search(
        self,
        commodity_group: str | None = None,
        commodity: str | None = None,
        price_arrivals: str = "Price",
    ) -> list[dict]:
        """
        Returns a (possibly empty) list of row-dicts.
        Returns [] instead of raising if there is simply no data today.
        """
        self.select_price_arrivals(price_arrivals)
        if commodity_group:
            self.select_commodity_group(commodity_group)
        if commodity:
            self.select_commodity(commodity)
        self.select_all_states()

        try:
            self.click_go()
        except NoDataError as e:
            print(f"⚠️  {e}")
            return []

        return self.extract_all_data()

    @staticmethod
    def save_data(data: list[dict], filename: str | None = None) -> str:
        if not filename:
            filename = f"agmarknet_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(filename, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
        print(f"💾  Saved → {filename}")
        return filename


# ======================================================================
if __name__ == "__main__":
    scraper = AgmarknetScraper(headless=True, slow_mo=50) #Headless should be true for pure terminal vps not rdps!
    try:
        scraper.start()
        data = scraper.search(
            price_arrivals="Price",
            commodity_group="Vegetables",
            commodity="Brinjal",
        )

        if not data:
            print("📭  No records found for the selected filters.")
        else:
            scraper.save_data(data, "potato_all_states.json")
            print("\n--- Sample (first 5 rows) ---")
            for row in data[:5]:
                print(row)
            print(f"\n🎉  {len(data)} total records")

    except Exception as exc:
        print(f"❌ Error: {exc}")
        if scraper.page:
            scraper.page.screenshot(path="error.png")
        raise
    finally:
        scraper.close()