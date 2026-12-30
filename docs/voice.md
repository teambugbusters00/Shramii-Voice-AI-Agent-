# Offline voice input and output

The assignment's local voice layer does not need ElevenLabs credentials or paid telephony. [Piper](https://github.com/OHF-Voice/piper1-gpl) performs real CPU ONNX speech synthesis in Hindi and English. [Vosk](https://alphacephei.com/vosk/models) performs real CPU audio transcription. The original assignment accepts text simulation; the voice layer is an optional extension with a real executable interface.

Setup:
```bash
pip install -r requirements-lock.txt -r requirements-voice.txt
python download_voice_models.py
python voice_adapter.py --interactive --language hi --play
python speech_input.py --audio /path/to/consented.wav --language hi
python speech_input.py --roundtrip
```
FFmpeg and ffplay are needed for decoding/playback. `voice_adapter.py` uses real offline model inference for prompts, collects the typed reply, runs the same real graph and synthesizes the resulting disposition. `speech_input.py` accepts WAV/recording, returns candidate transcript/confidence and requires explicit transcript confirmation before booking changes. Do not call real phone numbers; live carrier integration is a separate adapter.

## Measured
Six audio turns across two graph sessions (English urgent case, Hindi confirmed case) were synthesized. Durations range 3.448–12.190 s and synthesis times 0.476–1.325 s on this CPU run. [Actual timing, SHA256 and text](../results/voice_results.json). These are inference times after model load, not telephone latency.

[Two actual ASR round-trip records](../results/speech_roundtrip.json): synthetic Piper output → Vosk. English recognized the utterance without a material word error; Hindi misrecognized the appliance word as "फ्रेंच" instead of "फ्रिज". This is why **ASR never automatically commits a booking**. This is a two-utterance synthetic smoke test, not an accuracy benchmark for real people or telephone audio.

## Licensing and boundaries
Piper engine GPL-3.0; voice model cards at [English Lessac](https://huggingface.co/rhasspy/piper-voices/blob/b35e8d70c72a6e090b48d2886a80bce91d8a9593/en/en_US/lessac/medium/MODEL_CARD) and [Hindi Priyamvada](https://huggingface.co/rhasspy/piper-voices/blob/b35e8d70c72a6e090b48d2886a80bce91d8a9593/hi/hi_IN/priyamvada/medium/MODEL_CARD). Hindi training dataset is CC BY-NC-SA 4.0; English model card links to Lessac dataset terms. These voices are used here only for noncommercial research/assignment testing. Confirm suitable voice rights before a commercial deployment or select approved voice checkpoints. Vosk small English/Hindi models are listed as Apache-2.0. Exact checksums and official URLs are in download_voice_models.py. We do not redistribute model weights or any user's reference audio.

No live calls, voice identity verification, or cloning of real customers/employees. If testing voice conversion, it must use explicit speaker consent and private audio, separate from the public repo.
