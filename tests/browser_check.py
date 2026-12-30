"""Real browser regression for text workflow and responsive console, no voice model downloads."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def main():
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
        page=b.new_page(viewport={"width":1400,"height":1000})
        page.goto("http://127.0.0.1:8000",wait_until="domcontentloaded")
        page.locator("#token").fill(os.environ["AGENT_API_TOKEN"])
        page.locator("#connect").click()
        page.wait_for_function("document.querySelector('#holds').textContent === '10'")
        page.locator("#details").fill("Fridge not cooling, landmark: Clock Tower, 09:00")
        page.locator("#submit").click()
        page.wait_for_function("document.querySelector('#decision').textContent.includes('confirmed')")
        page.wait_for_function("document.querySelector('#ready').textContent === '1'")
        page.locator("#coverage").click()
        page.wait_for_function("document.querySelector('#coverage-result').textContent.includes('safe matching')")
        page.locator("#token").fill("")
        page.screenshot(path=str(ROOT/"results/console-desktop.png"),full_page=True)
        mobile=b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        mobile.goto("http://127.0.0.1:8000",wait_until="domcontentloaded")
        assert mobile.evaluate("document.documentElement.scrollWidth - innerWidth")<=1
        mobile.screenshot(path=str(ROOT/"results/console-mobile.png"),full_page=True)
        b.close()
    print("PASS: desktop confirmation API, dispatch readiness, shift coverage, mobile layout")
if __name__=="__main__":main()
