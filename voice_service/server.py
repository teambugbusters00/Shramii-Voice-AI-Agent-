"""Isolated bounded voice synthesis service. Requires a server-held token.
The reference is the previously published AI-synthesized approved voice clip, not raw audio.
"""
import os
os.environ.setdefault('MALLOC_ARENA_MAX','1');os.environ.setdefault('OMP_NUM_THREADS','1')
import hmac,json,io,re,threading,time,wave,ctypes,resource,base64,hashlib
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from functools import lru_cache
import numpy as np,soundfile as sf,sherpa_onnx
from admission import VoiceAdmission
BASE=Path(__file__).resolve().parent;M=BASE/'models';MODEL=M/'sherpa-onnx-zipvoice-distill-int8-zh-en-emilia'
TOKEN=os.environ.get('SHIFTRELAY_VOICE_SERVICE_TOKEN','');guard=VoiceAdmission();started=time.monotonic();count=0
REF=BASE.parent/'web/assets/voice/confirmed.mp3'
if not REF.exists():REF=BASE/'confirmed.mp3'
CACHE=Path("/tmp/shiftrelay-voice-cache-v1");CACHE.mkdir(exist_ok=True)
REFERENCE_TEXT='Customer confirmed and supplied all required details.'
REFERENCE_DIGEST=hashlib.sha256(REF.read_bytes()).hexdigest()
@lru_cache(maxsize=1)
def runtime():
 cfg=sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(zipvoice=sherpa_onnx.OfflineTtsZipvoiceModelConfig(tokens=str(MODEL/'tokens.txt'),encoder=str(MODEL/'encoder.int8.onnx'),decoder=str(MODEL/'decoder.int8.onnx'),lexicon=str(MODEL/'lexicon.txt')+','+str(M/'lexicon-en-us.txt'),vocoder=str(M/'vocos_24khz.onnx')),debug=False,num_threads=1,provider='cpu'))
 assert cfg.validate();tts=sherpa_onnx.OfflineTts(cfg);ref,rate=sf.read(REF,dtype='float32');ref=ref if ref.ndim==1 else ref.mean(axis=1)
 # Resample by linear interpolation only when needed. Clip already carries a 24 kHz source.
 if rate!=24000:ref=np.interp(np.arange(round(len(ref)*24000/rate))*rate/24000,np.arange(len(ref)),ref).astype('float32');rate=24000
 return tts,ref,rate

def phrases(text,limit=23):
 words=text.split();acc=[];curr=''
 for w in words:
  if len(w)>limit:raise ValueError('Unsupported long token')
  if curr and len(curr)+1+len(w)>limit:acc.append(curr);curr=w
  else:curr=(curr+' '+w).strip()
 if curr:acc.append(curr)
 return acc

def wave_bytes(samples,sr):
 pcm=(np.clip(samples,-.97,.97)*32767).astype('<i2');f=io.BytesIO()
 with wave.open(f,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(sr);w.writeframes(pcm.tobytes())
 return f.getvalue()
def synthesize_parts(text):
 tts,ref,rate=runtime();conf=sherpa_onnx.GenerationConfig();conf.reference_audio=ref;conf.reference_sample_rate=rate;conf.reference_text=REFERENCE_TEXT;conf.num_steps=2;conf.extra['min_char_in_sentence']='10'
 for phrase in phrases(text):
  key=hashlib.sha256(('zipvoice-v1:'+REFERENCE_DIGEST+':'+phrase).encode()).hexdigest();path=CACHE/(key+'.npy');samples=None;sr=24000
  try:
   if path.exists():
    cached=np.load(path,allow_pickle=False)
    if cached.ndim==1 and 0<len(cached)<=sr*8:samples=cached;os.utime(path,None)
  except (OSError,ValueError):samples=None
  if samples is None:
   a=tts.generate(phrase,conf);sr=a.sample_rate
   if not len(a.samples):raise RuntimeError('Speech synthesis failed')
   samples=np.asarray(a.samples,dtype='float32');del a
   # Cache only synthesized segments, never customer audio or a voice embedding.
   if sr==24000 and len(samples)<=sr*8:
    try:
     with open(path.with_suffix('.tmp'),'wb') as f:np.save(f,samples,allow_pickle=False)
     os.replace(path.with_suffix('.tmp'),path)
     files=sorted(CACHE.glob('*.npy'),key=lambda p:p.stat().st_mtime,reverse=True)
     for stale in files[48:]:stale.unlink(missing_ok=True)
    except OSError:pass
  yield samples,sr
  del samples
  try:ctypes.CDLL('libc.so.6').malloc_trim(0)
  except OSError:pass
def synthesize(text):
 out=[];sr=24000
 for samples,sr in synthesize_parts(text):out.extend((samples,np.zeros(int(sr*.045),dtype='float32')))
 return wave_bytes(np.concatenate(out),sr)
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def respond(self,status,body,kind='application/json'):
  self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
 def do_GET(self):
  if self.path!='/health':return self.respond(404,b'{}')
  self.respond(200,json.dumps({'status':'ok','reference':'AI-generated approved voice','model':'zipvoice-int8','configured':bool(TOKEN),'loaded':bool(runtime.cache_info().currsize),'admission':guard.status()}).encode())
 def do_POST(self):
  global count
  if self.path not in ('/synthesize','/synthesize-stream'):return self.respond(404,b'{}')
  if not TOKEN or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+TOKEN):return self.respond(401,b'{}')
  try:
   n=int(self.headers.get('Content-Length','0'));assert 0<n<=1600;d=json.loads(self.rfile.read(n));text=d['text'];assert isinstance(text,str) and 0<len(text)<=165 and re.fullmatch(r'[\x20-\x7E]+',text)
  except Exception:return self.respond(400,b'{"detail":"Invalid request"}')
  if not guard.acquire(timeout=12):return self.respond(429,b'{"detail":"Voice queue full or wait expired"}')
  try:
   if count>=50:return self.respond(429,b'{"detail":"Voice quota exhausted"}')
   count+=1;start=time.monotonic()
   if self.path=='/synthesize-stream':
    self.send_response(200);self.send_header('Content-Type','application/x-ndjson');self.send_header('Cache-Control','no-store');self.send_header('X-Accel-Buffering','no');self.end_headers()
    try:
     for i,(samples,sr) in enumerate(synthesize_parts(text)):
      data=wave_bytes(samples,sr);line=json.dumps({'type':'audio','index':i,'wav':base64.b64encode(data).decode()}).encode()+b'\n';self.wfile.write(line);self.wfile.flush()
      if i==0:print('First streamed voice segment',round(time.monotonic()-start,2),'seconds',flush=True)
     self.wfile.write(b'{"type":"done"}\n');self.wfile.flush();print('Voice stream complete',round(time.monotonic()-start,2),'seconds',flush=True)
    except (BrokenPipeError,ConnectionResetError):pass
    except Exception as e:
     print('Stream failed',type(e).__name__,flush=True)
     try:self.wfile.write(b'{"type":"error"}\n');self.wfile.flush()
     except OSError:pass
    return
   audio=synthesize(text);print('Voice generated',round(time.monotonic()-start,2),'seconds; RSS MiB',round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1),flush=True);return self.respond(200,audio,'audio/wav')
  except Exception as e:print('Synthesis failed',type(e).__name__,flush=True);return self.respond(503,b'{"detail":"Voice synthesis unavailable"}')
  finally:guard.release()
if __name__=='__main__':
 if not TOKEN:raise SystemExit('Voice service token required')
 start=time.monotonic();runtime();print('Voice model ready',round(time.monotonic()-start,2),'seconds',flush=True)
 ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
