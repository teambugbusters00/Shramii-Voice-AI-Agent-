"""Download exact upstream voice models; do not redistribute their weights."""
import requests,hashlib,zipfile,shutil
from pathlib import Path
ROOT=Path(__file__).parent
REV="b35e8d70c72a6e090b48d2886a80bce91d8a9593"
VOICES={
"en/en_US/lessac/medium/en_US-lessac-medium":("5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f","efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0"),
"hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium":("aa63bcf2cd493b55a450f280e23cf77f03afc9af7015e6e5acd43b652f166c88","5efc0ccf7529f3528996d46e0fac1f969f681d44a8e55bfa6236ff8841b5d52d")}
ASR={"vosk-model-small-en-us-0.15":"30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498","vosk-model-small-hi-0.22":"7c50a10866889f0ac21d912c20537a055a597ed09fc1d3e5bcd798f9f0017e48"}
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
def get(url,path,expected):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() and digest(path)==expected:return
    tmp=path.with_suffix(path.suffix+".part")
    with requests.get(url,stream=True,timeout=(20,60)) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for b in r.iter_content(1024*1024):f.write(b)
    if digest(tmp)!=expected:tmp.unlink();raise RuntimeError(f"Checksum mismatch: {path.name}")
    tmp.replace(path)
def main():
    for path,checks in VOICES.items():
        for ext,sha in zip((".onnx",".onnx.json"),checks):
            get(f"https://huggingface.co/rhasspy/piper-voices/resolve/{REV}/{path}{ext}",ROOT/"tts_models"/(Path(path).name+ext),sha)
    for model,sha in ASR.items():
        dest=ROOT/"asr_models";archive=dest/(model+".zip");get(f"https://alphacephei.com/vosk/models/{model}.zip",archive,sha)
        with zipfile.ZipFile(archive) as z:
            for m in z.infolist():
                resolved=(dest/m.filename).resolve()
                if dest.resolve() not in resolved.parents and resolved!=dest.resolve():raise RuntimeError("Unsafe archive path")
            z.extractall(dest)
    print("Verified upstream voice checkpoints. Use only within the model licenses.")
if __name__=="__main__":main()
