from fastapi.testclient import TestClient
from render_start import app

def test_handsfree_controls_and_capture_lifecycle():
    with TestClient(app) as c:
        h=c.get('/').text;s=c.get('/assets/studio.js').text
        assert 'id="start-voice"' in h and 'id="voice-consent"' in h
        assert 'Confirm automatic transcription consent first' in s
        assert 'await sendTurn(transcript)' in s and 'afterAgentSpeech(run)' in s
        assert 'stopLiveVoice();try' in s and 'getTracks().forEach(t=>t.stop())' in s
        assert 'X-Audio-Consent' in s
