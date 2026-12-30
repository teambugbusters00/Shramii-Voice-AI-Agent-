from pathlib import Path
from fastapi.testclient import TestClient
from render_start import app
ROOT=Path(__file__).resolve().parents[1]
CLIPS=("greeting","details","confirmed","no-answer","cancelled","closed")
def test_disclosed_fixed_voice_assets_are_public_but_no_reference_or_model():
    with TestClient(app) as c:
        html=c.get("/").text
        assert "AI-synthesized Vijay voice" in html
        script=c.get("/assets/studio.js").text
        assert "Object.hasOwn(FIXED_CLONED_PROMPTS,text)" in script
        assert 'const clip=english&&' in script
        for clip in CLIPS:
            response=c.get(f"/assets/voice/{clip}.mp3")
            assert response.status_code==200
            assert response.headers["content-type"].startswith("audio/")
            assert len(response.content)>1000
            assert f':"{clip}"' in script
        voice_dir=ROOT/"web/assets/voice"
        assert {p.name for p in voice_dir.iterdir()}=={clip+".mp3" for clip in CLIPS}
