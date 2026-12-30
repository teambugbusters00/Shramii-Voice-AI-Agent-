"""Actual browser regression across agent studio, voice playground, developer API and mobile."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def main():
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
        page=b.new_page(viewport={"width":1440,"height":1000})
        page.goto("http://127.0.0.1:8000",wait_until="domcontentloaded")
        page.locator("#token").fill(os.environ["AGENT_API_TOKEN"])
        page.locator("#connect").click()
        page.wait_for_function("document.querySelector('#kpi-calls').textContent === '0'")
        page.screenshot(path=str(ROOT/"results/studio-overview.png"),full_page=True)
        page.locator('[data-view="studio"]').click()
        page.locator("#cfg-name").fill("ShiftRelay Test Agent")
        page.locator("#save-config").click()
        page.wait_for_function("document.querySelector('#config-status').textContent.includes('Saved')")
        page.screenshot(path=str(ROOT/"results/studio-agent.png"),full_page=True)
        page.locator('[data-view="playground"]').click()
        page.locator("#speak-enabled").uncheck()
        page.locator("#visit").select_option("V01")
        page.locator("#start-call").click()
        page.wait_for_function("document.querySelector('#call-state').textContent.includes('active')")
        assert page.locator("#session-caption").text_content()=="Session active"
        page.locator("#details").fill("1");page.locator("#submit").click()
        page.wait_for_function("document.querySelector('#chat').textContent.includes('Describe appliance')")
        page.locator("#details").fill("Fridge not cooling, landmark: Clock Tower, 09:00");page.locator("#submit").click()
        page.wait_for_function("document.querySelector('#decision').dataset.state === 'confirmed'")
        assert page.locator("#decision .outcome-title").text_content()=="Visit confirmed"
        assert page.locator("#session-caption").text_content()=="Session completed"
        assert page.locator("#decision .outcome-badge").text_content()=="Dispatch ready"
        text=page.locator("#decision").inner_text()
        assert "{" not in text and "estimated_input_tokens" not in text
        page.screenshot(path=str(ROOT/"results/studio-playground.png"),full_page=True)
        page.locator('[data-view="overview"]').click()
        page.wait_for_function("document.querySelector('#kpi-ready').textContent === '1'")
        page.locator('[data-view="integrations"]').click()
        page.wait_for_function("document.querySelector('#api-base').textContent.includes('127.0.0.1')")
        page.locator("#hook-visit").select_option("V02");page.locator("#trigger-hook").click()
        page.wait_for_function("document.querySelector('#hook-response').textContent.includes('decision')")
        page.screenshot(path=str(ROOT/"results/studio-integrations.png"),full_page=True)
        page.locator('[data-view="coverage"]').click();page.locator("#coverage").click()
        page.wait_for_function("document.querySelector('#coverage-result').textContent.includes('safe matching')")
        mobile=b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        mobile.goto("http://127.0.0.1:8000",wait_until="domcontentloaded")
        assert mobile.evaluate("document.documentElement.scrollWidth - innerWidth")<=1
        mobile.locator("#token").fill(os.environ["AGENT_API_TOKEN"])
        mobile.locator("#connect").click()
        mobile.wait_for_function("document.querySelector('#kpi-calls').textContent !== '—'")
        mobile.evaluate("setView('playground')")
        mobile.locator("#speak-enabled").uncheck()
        mobile.locator("#visit").select_option("V03")
        mobile.locator("#start-call").click()
        mobile.wait_for_function("document.querySelector('#call-state').textContent.includes('active')")
        assert mobile.locator("#session-caption").text_content()=="Session active"
        mobile.locator("#no-answer").click()
        mobile.wait_for_function("document.querySelector('#decision').dataset.state === 'review'")
        assert mobile.locator("#decision .outcome-title").text_content()=="No answer"
        assert mobile.locator("#session-caption").text_content()=="Session completed"
        assert mobile.locator("#decision .outcome-badge").text_content()=="Manual review required"
        assert "{" not in mobile.locator("#decision").inner_text()
        assert mobile.evaluate("document.documentElement.scrollWidth - innerWidth")<=1
        mobile.screenshot(path=str(ROOT/"results/studio-mobile.png"),full_page=True)
        b.close()
    print("PASS: actual browser agent configuration, conversation, signed webhook, coverage and responsive console")
if __name__=="__main__":main()
