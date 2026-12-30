from pathlib import Path
import hashlib,tarfile,urllib.request
root=Path(__file__).resolve().parent/'models';root.mkdir(exist_ok=True)
base='https://github.com/k2-fsa/sherpa-onnx/releases/download/'
items=[('tts-models/sherpa-onnx-zipvoice-distill-int8-zh-en-emilia.tar.bz2','model.tar.bz2','77219c8b40f4ee8d73a7f902305ff6c1128ef9b54461c41b4ca6ed890b6c2803'),('vocoder-models/vocos_24khz.onnx','vocos_24khz.onnx','bcb3b970e384161c4d634f0bb9e999ff1c471b34c9bc0b1049a5014065ed3cc0'),('tts-models/lexicon-en-us.txt','lexicon-en-us.txt','8b67ae549a465eee78f92ecb74644ad90c3c58ce65f19c68baf85878a10ef73a')]
for remote,name,expected in items:
 p=root/name
 if not p.exists():urllib.request.urlretrieve(base+remote,p)
 with p.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
 if actual!=expected:raise RuntimeError('Unexpected model checksum: '+name)
with tarfile.open(root/'model.tar.bz2') as f:f.extractall(root,filter='data')
(root/'model.tar.bz2').unlink()
print('Model assets verified. No private voice reference included.')
