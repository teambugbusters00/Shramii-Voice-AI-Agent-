"""Actual browser regression across agent studio, voice playground, developer API and mobile."""
import os, io, wave
from urllib.parse import urlsplit
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def main():
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True,args=["--no-sandbox","--disable-dev-shm-usage","--use-fake-device-for-media-stream","--use-fake-ui-for-media-stream"])
        page=b.new_page(viewport={"width":1440,"height":1000})
        page.goto("http://127.0.0.1:8000",wait_until="domcontentloaded")
        page.locator("#token").fill(os.environ["AGENT_API_TOKEN"])
        page.locator("#connect").click()
        page.wait_for_function("document.querySelector('#kpi-calls').textContent === '0'")
        assert page.locator('.kg-card').is_visible()
        assert page.locator('#kg-token-estimate').text_content()=="0"
        assert page.locator('.kg-desktop .kg-node').count()==16
        page.locator("#menu").click()
        assert not page.locator("#sidebar").is_visible()
        page.locator("#menu").click()
        assert page.locator("#sidebar").is_visible()
        page.screenshot(path=str(ROOT/"results/studio-overview.png"),full_page=True)
        page.locator('[data-view="studio"]').click()
        page.locator("#cfg-name").fill("ShiftRelay Test Agent")
        page.locator("#save-config").click()
        page.wait_for_function("document.querySelector('#config-status').textContent.includes('Saved')")
        page.screenshot(path=str(ROOT/"results/studio-agent.png"),full_page=True)
        page.locator('[data-view="playground"]').click()
        assert page.locator('#view-playground .voice-engine-note a').get_attribute('href') == 'https://shramii-shiftrelay-voice-engine.onrender.com/health'
        assert not page.locator('#phone-code').is_visible()
        page.locator('.phone-advanced summary').click()
        assert page.locator('#phone-code').is_visible()
        page.locator('.phone-advanced summary').click()
        page.locator('[data-view="cloning"]').click()
        assert page.locator('#view-cloning').is_visible()
        assert 'sherpa-onnx-zipvoice-distill-int8-zh-en-emilia' in page.locator('#view-cloning').inner_text()
        page.locator('[data-view="observability"]').click()
        assert page.locator('#view-observability').is_visible()
        assert page.locator('#view-observability a[href*="aws.smith.langchain.com/public/"]').count() == 2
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
        page.locator('[data-view="knowledge"]').click()
        assert "₹199" in page.locator(".price-list-card").inner_text()
        assert "Not quoted" in page.locator(".price-list-card").inner_text()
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
        assert mobile.locator(".kg-mobile").is_visible()
        assert not mobile.locator(".kg-desktop").is_visible()
        assert mobile.evaluate("document.querySelector(\".kg-mobile\").getBoundingClientRect().width <= innerWidth")
        assert mobile.locator("#menu").get_attribute("aria-expanded")=="false"
        mobile.locator("#menu").click()
        assert mobile.locator("#menu").get_attribute("aria-expanded")=="true"
        mobile.locator("#drawer-close").click()
        assert mobile.locator("#menu").get_attribute("aria-expanded")=="false"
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
        # Real browser MediaRecorder with a synthetic fake microphone; intercept only the
        # transcription provider because CI has no live user microphone / API consent.
        voice=b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,permissions=["microphone"])
        voice.route("**/health",lambda route:route.fulfill(status=200,json={"status":"ok","public_mode":False,"transcription_enabled":True,"dynamic_clone_configured":False}))
        captured=[]
        def transcribe(route):
            req=route.request;body=req.post_data_buffer
            assert body and len(body)>10 and req.headers.get("x-audio-consent")=="confirmed"
            captured.append(len(body));transcript="One, I would like to confirm my appointment." if len(captured)==1 else "Fridge not cooling, landmark: Clock Tower, 09:00"
            route.fulfill(status=200,json={"transcript":transcript})
        voice.route("**/v1/transcribe/en",transcribe)
        voice.goto("http://127.0.0.1:8000",wait_until="domcontentloaded");voice.locator("#token").fill(os.environ["AGENT_API_TOKEN"]);voice.locator("#connect").click();voice.wait_for_function("document.querySelector('#kpi-calls').textContent !== '—'")
        voice.evaluate("setView('playground')");voice.locator("#visit").select_option("V04");voice.locator("#voice-consent").check();voice.locator("#start-voice").click()
        voice.wait_for_function("document.querySelector('#voice-turn').textContent.includes('Finish speaking')",timeout=30000)
        voice.wait_for_timeout(1100);voice.locator("#voice-turn").click()
        voice.wait_for_function("document.querySelector('#chat').textContent.includes('Describe appliance')",timeout=30000)
        assert 'confirm my appointment' in voice.locator('#chat').inner_text() and len(captured)==1
        voice.wait_for_function("document.querySelector('#voice-turn').textContent.includes('Finish speaking')",timeout=30000)
        voice.wait_for_timeout(1100);voice.locator("#voice-turn").click()
        voice.wait_for_function("document.querySelector('#session-caption').textContent === 'Session completed'",timeout=30000)
        assert len(captured)==2 and 'Fridge not cooling' in voice.locator('#chat').inner_text()
        assert voice.evaluate("liveStream === null && !liveVoice")
        # Audio file picker is a real button and does not upload audio until
        # the explicit Transcribe control and consent confirmation.
        with io.BytesIO() as buf:
            with wave.open(buf,"wb") as wav:
                wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000);wav.writeframes(b"\\0\\0"*1600)
            audio_bytes=buf.getvalue()
        voice.on("dialog", lambda dlg: dlg.accept())
        assert voice.locator("#audio-file-button").is_enabled()
        with voice.expect_file_chooser() as chooser:
            voice.locator("#audio-file-button").click()
        chooser.value.set_files({"name":"synthetic.wav","mimeType":"audio/wav","buffer":audio_bytes})
        assert voice.locator("#transcribe").is_enabled()
        voice.locator("#transcribe").click()
        assert len(captured)==2
        assert "consent" in voice.locator("#speech-status").inner_text()
        voice.locator("#file-consent").check()
        voice.locator("#transcribe").click()
        voice.wait_for_function("document.querySelector(\"#audio-transcript\").value.includes(\"Fridge not cooling\")")
        assert len(captured)==3
        voice.locator("#speak-enabled").uncheck()
        voice.locator("#visit").select_option("V05")
        voice.locator("#start-call").click()
        voice.wait_for_function("document.querySelector('#session-caption').textContent === 'Session active'")
        assert "Fridge not cooling" in voice.locator("#details").input_value()
        assert len(captured)==3

        # Emulate exact public-sandbox expiry from a Render restart. Forward valid
        # requests to the local backend; do not replay an expired turn or mutation.
        pub=b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        pub.route("**/health",lambda route:route.fulfill(status=200,json={"status":"ok","public_mode":True,"transcription_enabled":False,"dynamic_clone_configured":False}))
        sandbox={"n":0,"expire":False}
        def new_sandbox(route):
            sandbox["n"]+=1
            sandbox["expire"]=False
            route.fulfill(status=200,json={"base_path":f"/sandbox/ui-test-{sandbox['n']}","api_key":os.environ["AGENT_API_TOKEN"]})
        pub.route("**/sandbox/new",new_sandbox)
        def sandbox_api(route):
            path=urlsplit(route.request.url).path
            if sandbox["expire"]:
                route.fulfill(status=401,json={"detail":"Expired or unknown sandbox"})
            else:
                route.fulfill(response=route.fetch(url="http://127.0.0.1:8000/"+path.split("/",3)[3]))
        pub.route("**/sandbox/*/v1/**",sandbox_api)
        pub.goto("http://127.0.0.1:8000",wait_until="domcontentloaded")
        pub.wait_for_function("document.querySelector('#kpi-calls').textContent !== '—'")
        assert sandbox["n"]==1
        sandbox["expire"]=True
        pub.locator("#refresh").click()
        pub.wait_for_function("document.querySelector('#toast').textContent.includes('fresh workspace')")
        assert sandbox["n"]==2 and pub.locator("#session-caption").text_content()=="No active session"
        b.close()
    print("PASS: console, webhooks, mobile, fake mic, audio file chooser, and expired sandbox recovery (speech provider mocked)")
if __name__=="__main__":main()
