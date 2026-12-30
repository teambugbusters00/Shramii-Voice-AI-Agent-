"use strict";
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const titles={overview:"Overview",studio:"Agent Studio",playground:"Voice Playground",cloning:"Voice Cloning",observability:"Observability",calls:"Calls & sessions",knowledge:"Knowledge base",schedule:"Dispatch schedule",coverage:"Workforce coverage",integrations:"API & webhooks"};
let ctx={publicMode:false,base:"",key:"",connected:false,health:{},agent:null,integrations:null,visits:[],active:null,turns:0,configDirty:false,view:"overview",snippet:"curl",reveal:false,revealHook:false};
let toastTimer,recognition;
function toast(message,bad=false){const n=$("toast");n.textContent=message;n.className="toast show"+(bad?" error":"");clearTimeout(toastTimer);toastTimer=setTimeout(()=>n.className="toast",4000)}
function status(ok,msg){ctx.connected=ok;$("connection-badge").className="status-pill"+(ok?"":" offline");$("connection-badge").replaceChildren(el("i"),document.createTextNode(ok?" Connected":" Offline"));$("connection").textContent=msg;$("connection-panel").classList.toggle("hidden",ok)}
function setView(view){if(!titles[view])return;ctx.view=view;document.querySelectorAll(".view").forEach(n=>n.classList.toggle("active",n.id==="view-"+view));document.querySelectorAll(".nav").forEach(n=>n.classList.toggle("active",n.dataset.view===view));$("page-title").textContent=titles[view];closeDrawer();if(view==="integrations"&&ctx.connected)loadIntegrations().catch(showError);if(view==="knowledge"&&ctx.connected)loadKnowledge().catch(showError);if(view==="calls"&&ctx.connected)loadCalls().catch(showError);window.scrollTo({top:0,behavior:"instant"})}
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>setView(b.dataset.view));document.querySelectorAll("[data-go]").forEach(b=>b.onclick=()=>setView(b.dataset.go));const navMedia=window.matchMedia("(max-width: 1100px)");
function syncNav(){const open=navMedia.matches?$("sidebar").classList.contains("open"):!$("app-shell").classList.contains("sidebar-collapsed");$("menu").setAttribute("aria-expanded",String(open));$("drawer-scrim").hidden=!(navMedia.matches&&open)}
function closeDrawer(){if(navMedia.matches)$("sidebar").classList.remove("open");syncNav()}
$("menu").onclick=()=>{if(navMedia.matches)$("sidebar").classList.toggle("open");else $("app-shell").classList.toggle("sidebar-collapsed");syncNav()};
$("drawer-close").onclick=closeDrawer;$("drawer-scrim").onclick=closeDrawer;
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&navMedia.matches&&$("sidebar").classList.contains("open")){closeDrawer();$("menu").focus()}});
navMedia.addEventListener("change",()=>{$("sidebar").classList.remove("open");syncNav()});syncNav();
function expiredSandbox(e){return ctx.publicMode&&/expired or unknown sandbox/i.test(String(e?.message||e))}
function showError(e){toast(expiredSandbox(e)?"This temporary workspace expired. Press Refresh to open a fresh one.":String(e.message||e),true)}
async function request(path,options={}){
 const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),options.timeoutMs||35000);
 try{const headers={...(options.headers||{})};if(ctx.key)headers.Authorization="Bearer "+ctx.key;if(typeof options.body==="string"&&!headers["Content-Type"])headers["Content-Type"]="application/json";
 const res=await fetch(ctx.base+path,{...options,headers,signal:controller.signal});
 if(!res.ok){let msg="HTTP "+res.status;try{const p=await res.json();msg=typeof p.detail==="string"?p.detail:JSON.stringify(p.detail||p)}catch{}throw new Error(msg)}
 return res;
 }finally{clearTimeout(timer)}
}
async function api(path,opts={}){return(await request(path,opts)).json()}
async function bootstrap(){
 try{const r=await fetch("/health");if(!r.ok)throw Error("Service health check failed");ctx.health=await r.json();ctx.publicMode=!!ctx.health.public_mode;if(ctx.health.dynamic_clone_configured)$("voice-source").textContent="AI-synthesized Vijay voice for English replies; device fallback is labeled.";
 if(ctx.publicMode){
  $("token").type="password";$("token").readOnly=true;let saved;try{saved=JSON.parse(sessionStorage.getItem("shiftrelay_workspace_v2")||"null")}catch{}
  if(saved?.base&&saved?.key){ctx.base=saved.base;ctx.key=saved.key;try{await api("/v1/agent");await connected();return}catch{sessionStorage.removeItem("shiftrelay_workspace_v2");ctx.key="";ctx.base=""}}
  await createSandbox();
 }else{status(false,"Enter the local AGENT_API_TOKEN. It stays in this tab, not in application logs.")}
 }catch(e){status(false,e.message);showError(e)}
}
async function createSandbox(){let r=await fetch("/sandbox/new",{method:"POST"});if(!r.ok){const p=await r.json().catch(()=>({}));throw Error(p.detail||"Unable to create workspace")}
 const d=await r.json();ctx.base=d.base_path;ctx.key=d.api_key;try{sessionStorage.setItem("shiftrelay_workspace_v2",JSON.stringify({base:ctx.base,key:ctx.key}))}catch{};await connected()}
async function connected(){ctx.agent=await api("/v1/agent");status(true,"Connected to your isolated voice workspace.");$("token").value=ctx.key;await refreshAll();configureSpeechControls()}
$("connect").onclick=async()=>{try{if(ctx.publicMode)await createSandbox();else{ctx.base="";ctx.key=$("token").value.trim();if(!ctx.key)throw Error("Enter an API key.");await connected()}}catch(e){status(false,e.message);showError(e)}};
let refreshInFlight=false;
$("refresh").onclick=async()=>{
 if(refreshInFlight||turnInFlight)return;
 refreshInFlight=true;$("refresh").disabled=true;
 try{
  await refreshAll();toast("Workspace refreshed");
 }catch(e){
  if(!expiredSandbox(e)){showError(e);return}
  try{
   // Reconnect only on explicit refresh. Never replay a mutation or a previous call.
   ctx.active=null;ctx.turns=0;ctx.configDirty=false;ctx.agent=null;ctx.integrations=null;
   ctx.reveal=false;ctx.revealHook=false;ctx.key="";ctx.base="";
   try{sessionStorage.removeItem("shiftrelay_workspace_v2")}catch{}
   ++speechRun;if(promptAudio){promptAudio.pause();promptAudio=null}
   if(window.speechSynthesis)window.speechSynthesis.cancel();
   stopLiveVoice();setCallActive(false);$("details").value="";$("recording").value="";$("file-transcription-panel").hidden=true;$("file-consent").checked=false;$("audio-preview").hidden=true;$("audio-transcript").value="";
   $("token").value="";$("api-key-view").textContent="••••••••••••••••";$("hook-secret-view").textContent="••••••••••••••••";
   $("call-state").textContent="Ready to start";$("session-caption").textContent="No active session";
   $("conversation-meta").textContent="Previous temporary workspace expired. Start a new conversation.";
   $("turn-counter").textContent="0 turns";$("chat").replaceChildren();
   $("decision").className="decision";delete $("decision").dataset.state;$("decision").textContent="No decision yet.";
   status(false,"The old mock workspace expired; opening a new one…");await createSandbox();
   toast("A fresh workspace is ready. Start a new voice conversation.");
  }catch(err){status(false,"Could not create a fresh workspace. Press Connect to retry.");showError(err)}
 }finally{refreshInFlight=false;$("refresh").disabled=false}
};
function requireConnection(){if(!ctx.connected)throw Error("Connect the workspace first.")}
function pretty(d){return JSON.stringify(d,null,2)}
function formatValue(v){if(v===null||v===undefined)return "—";return String(v).replaceAll("_"," ")}
function tag(v){const text=formatValue(v);let cls="tag";if(/confirm|complete|ready|safe/.test(text))cls+=" green";else if(/human|pending|hold|review/.test(text))cls+=" orange";return el("span",text,cls)}
function table(items,columns,select){if(!items.length)return el("div","No records yet.","empty");const t=el("table"),tr=el("tr");
 columns.forEach(c=>tr.append(el("th",c[1])));const head=el("thead");head.append(tr);t.append(head);const body=el("tbody");
 items.forEach(row=>{const r=el("tr");if(select){r.className="clickable";r.tabIndex=0;r.onclick=()=>select(row);r.onkeydown=e=>{if(e.key==="Enter")select(row)}}
 columns.forEach(([prop,caption,kind])=>{const td=el("td");if(kind==="tag")td.append(tag(row[prop]));else if(kind==="date")td.textContent=row[prop]?new Date(row[prop]).toLocaleString():"—";else td.textContent=formatValue(row[prop]);r.append(td)});body.append(r)});t.append(body);return t}
function miniList(id,pairs){const w=$(id);w.replaceChildren();pairs.forEach(([k,v])=>{const row=el("div");row.append(el("span",k),el("strong",v));w.append(row)})}
function updateConfigUI(){if(!ctx.agent)return;const a=ctx.agent.config;miniList("agent-summary",[["Agent",a.name],["Default language",a.language==="hi"?"Hindi":"English"],["Model",ctx.agent.model_mode],["Turn budget",a.max_turns],["Token budget",a.input_token_estimate]]);miniList("runtime-summary",[["Selected model",ctx.agent.model_mode],["Groq",ctx.agent.providers?.groq?"Configured":"Not configured"],["Gemini",ctx.agent.providers?.gemini?"Configured":"Not configured"],["Speech output",ctx.health.dynamic_clone_configured?"AI-synthesized Vijay voice; dynamic English replies and labeled fallback":"AI-synthesized Vijay voice (fixed English prompts); device fallback"],["Speech input",ctx.health.transcription_enabled?(ctx.health.transcription_provider==="groq_whisper"?"Groq Whisper + mic":"Offline Vosk + mic"):"Device dictation / typed text"],["Fallback","Deterministic safety rules"],["Workspace","Isolated mock data"]]);
 if(!ctx.configDirty){const map={name:"name",provider:"model_provider",language:"language",en:"greeting_en",hi:"greeting_hi",rate:"voice_rate",faq:"faq_enabled",turns:"max_turns",budget:"input_token_estimate",timeout:"idle_seconds",retry:"invalid_retries",redirect:"off_topic_redirects"};Object.entries(map).forEach(([id,k])=>{$("cfg-"+id).value=String(a[k])});if(!ctx.active)$("lang").value=a.language}}
async function refreshAll(){
 requireConnection();const [m,a,v,s,c,h]=await Promise.all([api("/v1/metrics"),api("/v1/agent"),api("/v1/visits"),api("/v1/schedule"),api("/v1/calls"),api("/v1/human-review")]);ctx.agent=a;ctx.visits=v.items;
 $("kg-token-estimate").textContent=Number.isFinite(m.estimated_input_tokens)?m.estimated_input_tokens.toLocaleString():"—";$("kg-token-budget").textContent=Number.isFinite(a.config.input_token_estimate)?a.config.input_token_estimate.toLocaleString():"—";$("kg-handoffs").textContent=m.escalated??"—";$("kpi-calls").textContent=m.calls;$("kpi-confirmed").textContent=m.confirmed;$("kpi-review").textContent=m.escalated;$("kpi-ready").textContent=m.dispatch_ready;
 $("recent-calls").replaceChildren(table(c.items.slice(0,5),[["visit_id","Visit"],["decision","Outcome","tag"],["timestamp","Time","date"]],row=>{setView("calls");$("call-evidence").textContent=pretty(row)}));
 $("schedule-ready-count").textContent=s.dispatch_ready.length;$("schedule-holds-count").textContent=s.holds.length;const cols=[["visit_id","Visit"],["technician_id","Technician"],["slot","Slot"],["status","Status","tag"]];$("schedule-ready").replaceChildren(table(s.dispatch_ready,cols));$("schedule-holds").replaceChildren(table(s.holds,cols));$("human-list").replaceChildren(table(h.items,[["visit_id","Visit"],["decision","Outcome","tag"],["reason","Reason"]]));
 ["visit","hook-visit"].forEach(id=>{const select=$(id),prior=select.value;select.replaceChildren();v.items.filter(x=>/^V\d{2}$/.test(x.visit_id)).forEach(x=>{let o=el("option",x.visit_id+" · "+formatValue(x.status));o.value=x.visit_id;o.disabled=!!x.do_not_call||["cancelled","postponed"].includes(x.status);select.append(o)});if([...select.options].some(x=>x.value===prior&&!x.disabled))select.value=prior});
 updateConfigUI();if(ctx.view==="calls")await loadCalls();if(ctx.view==="knowledge")await loadKnowledge();if(ctx.view==="integrations")await loadIntegrations()
}
document.querySelectorAll("#view-studio input,#view-studio select,#view-studio textarea").forEach(x=>x.addEventListener("input",()=>{ctx.configDirty=true;$("config-status").textContent="Unsaved changes."}));
$("save-config").onclick=async()=>{try{requireConnection();const body={name:$("cfg-name").value,model_provider:$("cfg-provider").value,language:$("cfg-language").value,greeting_en:$("cfg-en").value,greeting_hi:$("cfg-hi").value,voice_rate:Number($("cfg-rate").value),faq_enabled:$("cfg-faq").value==="true",max_turns:Number($("cfg-turns").value),input_token_estimate:Number($("cfg-budget").value),idle_seconds:Number($("cfg-timeout").value),invalid_retries:Number($("cfg-retry").value),off_topic_redirects:Number($("cfg-redirect").value)};ctx.agent=await api("/v1/agent",{method:"PATCH",body:JSON.stringify(body)});ctx.configDirty=false;updateConfigUI();$("config-status").textContent="Saved. New conversations use these settings.";toast("Agent configuration saved")}catch(e){showError(e)}};
let micRecorder=null,micStream=null,micTimeout=null,micChunks=[],micSession=null,micBusy=false;
let uploadBusy=false;
function configureSpeechControls(){
 const browserSpeech=window.SpeechRecognition||window.webkitSpeechRecognition;const record=!!(navigator.mediaDevices?.getUserMedia&&window.MediaRecorder&&ctx.health.transcription_enabled);
 const fileReady=!!(ctx.connected&&ctx.health.transcription_enabled);
 $("recording").disabled=!fileReady;$("audio-file-button").disabled=!fileReady;
 $("transcribe").disabled=!fileReady||uploadBusy||!$("recording").files.length;$("mic").disabled=(!browserSpeech&&!record)||!ctx.active||micBusy;
 if(!ctx.active){$("speech-status").textContent=fileReady?"Select an audio file and approve transcription. You can preview the transcript before starting a conversation.":"Audio transcription provider unavailable or workspace not connected. You can still type a response.";if(micRecorder&&micRecorder.state==="recording"){micSession=null;micRecorder.stop()}}
 else if(record)$("speech-status").textContent=liveVoice?"Voice conversation is active; microphone automatically resumes after the agent.":"Press Dictate to record up to 15 seconds and transcribe after you stop. Consented/mock audio only.";
 else if(!browserSpeech)$("speech-status").textContent="Browser dictation unavailable. Type your response.";
}

// Only the explicit, finite prompts below can use the consented AI-cloned voice.
const FIXED_CLONED_PROMPTS=Object.freeze({
 "Hello, I am ShiftRelay. I can help confirm, cancel or reschedule your mock repair visit. Press 1, 2 or 3.":"greeting",
 "Describe appliance problem, a nearby landmark, and a preferred slot (09:00 / 11:00 / 14:00 / 16:00).":"details",
 "Customer confirmed and supplied all required details.":"confirmed",
 "No answer; log and request manual review, no visit confirmation.":"no-answer",
 "Customer explicitly cancelled; eligible waiting-list customer accepted freed slot.":"cancelled",
 "Conversation closed.":"closed"
});
let promptAudio=null,speechRun=0;
let liveVoice=false,liveRecording=null,liveStream=null,liveFrame=null,liveAudioContext=null,liveSerial=0,liveTimer=null,livePhase="idle",liveSource=null,liveForceSend=false,micPrepare=null;
function liveStatus(text,listening=false){$("live-voice-state").textContent=text;$("callwave").classList.toggle("listening",listening);if(ctx.active&&liveVoice)$("speech-status").textContent=text;const b=$("voice-turn");if(b){b.textContent=listening?"Finish speaking":"Talk to agent";b.disabled=!ctx.active||["connecting","transcribing"].includes(livePhase)}}
function liveTracks(enabled){if(liveStream)liveStream.getAudioTracks().forEach(t=>t.enabled=enabled)}
function stopLiveCapture(release=false){if(liveFrame!==null)cancelAnimationFrame(liveFrame);liveFrame=null;clearTimeout(liveTimer);liveTimer=null;if(liveSource){try{liveSource.disconnect()}catch{}liveSource=null}const recorder=liveRecording;liveRecording=null;if(recorder?.state==="recording")recorder.stop();liveTracks(false);if(release){if(liveStream)liveStream.getTracks().forEach(t=>t.stop());liveStream=null;if(liveAudioContext){liveAudioContext.close().catch(()=>{});liveAudioContext=null}micPrepare=null}$("callwave").classList.remove("listening")}
function stopLiveVoice(){liveVoice=false;liveSerial++;livePhase="idle";stopLiveCapture(true);if(recognition){try{recognition.abort()}catch{}recognition=null}liveStatus(ctx.active?"Voice mode paused. Tap Talk to agent to resume.":"Voice session ended.");$("start-voice").disabled=!!ctx.active}
function canHostedMic(){return !!(ctx.health.transcription_enabled&&navigator.mediaDevices?.getUserMedia&&window.MediaRecorder)}
async function prepareLiveMic(){
 if(!canHostedMic())return;
 if(liveStream?.getAudioTracks().some(t=>t.readyState==="live"))return;
 if(micPrepare)return micPrepare;
 // Initialize and resume in the explicit user-click task, before any navigation or agent audio.
 const AC=window.AudioContext||window.webkitAudioContext;
 if(AC&&!liveAudioContext){liveAudioContext=new AC();try{liveAudioContext.resume().catch(()=>{})}catch{}}
 micPrepare=(async()=>{const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});if(!liveVoice){stream.getTracks().forEach(t=>t.stop());return}liveStream=stream;liveTracks(false)})();
 try{await micPrepare}finally{micPrepare=null}
}
async function listenNext(){
 if(!liveVoice||!ctx.active||["listening","transcribing"].includes(livePhase))return;
 const sid=ctx.active,turn=++liveSerial;livePhase="connecting";liveStatus("Preparing microphone…");
 if(canHostedMic()){
  try{
   await prepareLiveMic();if(!liveVoice||ctx.active!==sid||turn!==liveSerial)return;
   if(!liveStream)throw Error("Microphone stream was unavailable");liveTracks(true);
   let analyser=null,samples=null;
   if(liveAudioContext){try{if(liveAudioContext.state==="suspended")await Promise.race([liveAudioContext.resume(),new Promise(resolve=>setTimeout(resolve,800))]);if(liveAudioContext.state==="running"){analyser=liveAudioContext.createAnalyser();analyser.fftSize=1024;liveSource=liveAudioContext.createMediaStreamSource(liveStream);liveSource.connect(analyser);samples=new Float32Array(analyser.fftSize)}}catch{analyser=null}}
   const types=["audio/webm;codecs=opus","audio/ogg;codecs=opus","audio/mp4"];const type=types.find(x=>MediaRecorder.isTypeSupported(x));const rec=type?new MediaRecorder(liveStream,{mimeType:type}):new MediaRecorder(liveStream);liveRecording=rec;liveForceSend=false;
   const chunks=[];let heard=false,lastSound=0,loudFrames=0,quietFrames=0;const start=performance.now();
   rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
   rec.onerror=()=>{if(turn===liveSerial){stopLiveVoice();liveStatus("Microphone recording failed. Tap Talk to agent to retry.")}};
   rec.onstop=async()=>{if(turn!==liveSerial||!liveVoice||ctx.active!==sid)return;const forced=liveForceSend;stopLiveCapture();if(!heard&&!forced&&analyser){livePhase="idle";liveStatus("No speech detected. Tap Talk to agent to listen again.");return}const audio=new Blob(chunks,{type:rec.mimeType||"audio/webm"});if(!audio.size){livePhase="idle";liveStatus("No microphone audio received. Tap Talk to agent to retry.");return}try{livePhase="transcribing";liveStatus("Transcribing and understanding…");const result=await api("/v1/transcribe/"+$("lang").value,{method:"POST",headers:{"Content-Type":audio.type,"X-Audio-Consent":"confirmed"},body:audio});if(turn!==liveSerial||ctx.active!==sid)return;const transcript=(result.transcript||"").trim();if(!transcript){livePhase="idle";liveStatus("No clear speech recognized. Tap Talk to agent to try again.");return}livePhase="speaking";liveStatus("Agent is replying…");await sendTurn(transcript)}catch(e){livePhase="idle";liveStatus("Voice input unavailable: "+e.message+". Tap Talk to agent to retry.");showError(e)}};
   function tick(){if(turn!==liveSerial||ctx.active!==sid||!liveVoice||rec.state!=="recording"||!analyser)return;analyser.getFloatTimeDomainData(samples);const rms=Math.sqrt(samples.reduce((sum,v)=>sum+v*v,0)/samples.length),now=performance.now();if(rms>.007){loudFrames++;quietFrames=0;lastSound=now;if(loudFrames>=3)heard=true}else{quietFrames++;if(quietFrames>10&&!heard)loudFrames=0}if((heard&&now-lastSound>750)||now-start>15000){rec.stop();return}liveFrame=requestAnimationFrame(tick)}
   rec.start(200);livePhase="listening";liveStatus(analyser?"Listening… speak, then pause or tap Finish speaking.":"Listening… tap Finish speaking when done.",true);if(analyser)liveFrame=requestAnimationFrame(tick);liveTimer=setTimeout(()=>{if(rec.state==="recording"){if(!analyser)liveForceSend=true;rec.stop()}},15000);return
  }catch(e){stopLiveCapture(true);if(turn===liveSerial){livePhase="idle";liveStatus("Microphone unavailable: "+e.message+". Allow microphone access and tap Talk to agent.");showError(e)}return}
 }
 const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Speech){stopLiveVoice();liveStatus("No compatible microphone recognition. Use text.");return}
 try{const sr=new Speech();recognition=sr;sr.lang=$("lang").value==="hi"?"hi-IN":"en-IN";sr.interimResults=true;sr.continuous=false;let received=false;sr.onresult=e=>{if(turn!==liveSerial||!liveVoice||ctx.active!==sid)return;const result=e.results[e.resultIndex];$("details").value=result[0].transcript;if(!result.isFinal)return;received=true;livePhase="speaking";liveStatus("Understanding…");sendTurn(result[0].transcript).catch(showError)};sr.onerror=e=>{if(turn===liveSerial){livePhase="idle";liveStatus("Recognition error: "+e.error+". Tap Talk to agent to retry.")}};sr.onend=()=>{if(turn===liveSerial&&!received&&liveVoice){livePhase="idle";liveStatus("No speech detected. Tap Talk to agent to listen again.")}};livePhase="listening";liveStatus("Listening…",true);sr.start()}catch(e){livePhase="idle";liveStatus(e.message)}
}
function afterAgentSpeech(run){if(run!==speechRun)return;finishActiveCaption();if(liveVoice&&ctx.active){livePhase="idle";listenNext()}}

async function playCloneStream(response,run,label,setSpeaking,deadline=Infinity){
 const reader=response.body.getReader(),decoder=new TextDecoder();let buffer="",played=false,done=false,failed=false;
 try{
  while(run===speechRun&&!done){
   const part=await beforeDeadline(reader.read(),played?Infinity:deadline);if(part.done)break;buffer+=decoder.decode(part.value,{stream:true});let newline;
   while((newline=buffer.indexOf("\n"))>=0&&run===speechRun){
    const raw=buffer.slice(0,newline);buffer=buffer.slice(newline+1);if(!raw)continue;const record=JSON.parse(raw);
    if(record.type==="done"){done=true;break}if(record.type==="error"){failed=true;break}if(record.type!=="audio")continue;
    const bytes=Uint8Array.from(atob(record.wav),c=>c.charCodeAt(0));const url=URL.createObjectURL(new Blob([bytes],{type:"audio/wav"}));const audio=new Audio(url);promptAudio=audio;audio.playbackRate=Math.min(1.2,Math.max(.8,ctx.agent?.config.voice_rate||1));
    try{await new Promise((resolve,reject)=>{audio.onplay=()=>{played=true;setSpeaking(true);if(label)label.textContent="AI-synthesized Vijay voice · streaming reply";if(liveVoice)liveStatus("Agent speaking…")};audio.onended=resolve;audio.onerror=reject;audio.onpause=resolve;audio.play().catch(reject)})}finally{URL.revokeObjectURL(url);if(promptAudio===audio)promptAudio=null;setSpeaking(false)}
   }
   if(failed)break;
  }
 }catch(e){failed=true}finally{reader.cancel().catch(()=>{});setSpeaking(false)}
 if(run!==speechRun)return true;
 if(!played)return false;
 if(!done||failed){if(label)label.textContent="AI-cloned stream interrupted; see complete reply in chat."}
 afterAgentSpeech(run);return true;
}
function beforeDeadline(p,deadline){
 if(!Number.isFinite(deadline))return p;
 let timer;return Promise.race([p,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("Voice startup timeout")),Math.max(0,deadline-performance.now()))})]).finally(()=>clearTimeout(timer))
}
let finishActiveCaption=()=>{};
async function speak(text,sid=ctx.active,caption=null){
 finishActiveCaption();const run=++speechRun;
 let ticker=null,position=0;const words=(text||"").split(/\s+/).filter(Boolean);
 const finishCaption=()=>{clearInterval(ticker);ticker=null;if(caption)caption.textContent=text;};
 finishActiveCaption=finishCaption;if(caption&&text&&$("speak-enabled").checked)caption.textContent="…";
 const beginCaption=()=>{if(!caption||ticker||run!==speechRun)return;caption.textContent="";position=0;const advance=()=>{if(run!==speechRun){finishCaption();return}caption.textContent=words.slice(0,++position).join(" ");$("chat").scrollTop=$("chat").scrollHeight;if(position>=words.length){clearInterval(ticker);ticker=null;}};advance();if(position<words.length)ticker=setInterval(advance,170);};

 if(liveVoice&&ctx.active){livePhase="speaking";liveTracks(false);liveStatus("Agent speaking…")}
 if(promptAudio){promptAudio.pause();promptAudio=null}
 if("speechSynthesis" in window)window.speechSynthesis.cancel();
 $("callwave").classList.remove("speaking");
 if(!$("speak-enabled").checked||!text){afterAgentSpeech(run);return;}
 const label=$("voice-source"), english=$("lang").value!=="hi";
 const setSpeaking=value=>{if(run===speechRun){$("callwave").classList.toggle("speaking",value);if(value&&position===0)beginCaption()}};
 function deviceVoice(){
  if(run!==speechRun)return;
  if(label)label.textContent="Device voice · dynamic or unsupported prompt";
  if(!("speechSynthesis" in window)){afterAgentSpeech(run);return;}
  let u=new SpeechSynthesisUtterance(text);u.lang=english?"en-IN":"hi-IN";
  u.rate=ctx.agent?.config.voice_rate||1;u.onstart=()=>setSpeaking(true);
  let finished=false;const done=()=>{if(finished)return;finished=true;clearTimeout(watchdog);setSpeaking(false);afterAgentSpeech(run)};const watchdog=setTimeout(done,Math.max(12000,text.length*120));u.onend=u.onerror=done;window.speechSynthesis.speak(u);
 }
 const clip=english&&Object.hasOwn(FIXED_CLONED_PROMPTS,text)&&FIXED_CLONED_PROMPTS[text];
 let source=clip?"/assets/voice/"+clip+".mp3":null,customURL=null,mode="fixed English prompt";
 if(!clip&&english&&sid&&ctx.health.dynamic_clone_configured){
  const waitClone=$("wait-clone").checked,deadline=waitClone?Infinity:performance.now()+8000;if(label)label.textContent=waitClone?"Preparing AI-cloned voice · may take time…":"Preparing AI-cloned voice · fast fallback enabled";if(liveVoice)liveStatus("Preparing voice…");
  try{const response=await request("/v1/conversation/"+encodeURIComponent(sid)+"/voice/latest?stream=true",{method:"POST",timeoutMs:waitClone?120000:8000});if(response.headers.get("Content-Type")?.includes("application/x-ndjson")&&response.body){if(await playCloneStream(response,run,label,setSpeaking,deadline))return;deviceVoice();return}const blob=await beforeDeadline(response.blob(),deadline);if(run!==speechRun)return;customURL=URL.createObjectURL(blob);source=customURL;mode="dynamic English reply"}catch(e){if(label)label.textContent="Dynamic clone unavailable, using device voice"}
 }
 if(run!==speechRun)return;
 if(!source||!("Audio" in window)){deviceVoice();return}
 const audio=new Audio(source);promptAudio=audio;const dispose=()=>{if(customURL){URL.revokeObjectURL(customURL);customURL=null}};
 audio.playbackRate=Math.min(1.2,Math.max(0.8,ctx.agent?.config.voice_rate||1));
 let failed=false;
 function fallback(){if(failed||run!==speechRun)return;failed=true;audio.pause();dispose();promptAudio=null;setSpeaking(false);deviceVoice()}
 audio.onplay=()=>{if(run===speechRun){if(label)label.textContent="AI-synthesized Vijay voice · "+mode;setSpeaking(true)}};
 audio.onended=()=>{if(run===speechRun){promptAudio=null;dispose();setSpeaking(false);afterAgentSpeech(run)}};
 audio.onerror=fallback;
 audio.play().catch(fallback);
}

$("speak-enabled").addEventListener("change",()=>{if(!$("speak-enabled").checked){if(liveVoice)stopLiveVoice();speak("")}});
const OUTCOME_COPY=Object.freeze({
 confirmed:["confirmed","Visit confirmed","Dispatch ready","The repair visit is confirmed. The required details were supplied."],
 confirmed_rescheduled:["confirmed","Visit rescheduled","Dispatch ready","The requested slot was available and the visit has been rebooked."],
 cancelled:["cancelled","Visit cancelled","Cancelled","The customer cancelled the visit. The original booking was released."],
 human_no_answer:["review","No answer","Manual review required","The customer did not answer. The visit remains unconfirmed and requires manual review."],
 human_invalid_key:["review","Invalid selection","Manual review required","The selection could not be understood after the allowed retries. The visit remains unconfirmed."],
 human_opt_out:["review","Opt-out recorded","Manual review required","Future calls are suppressed. The booking requires manual review."],
 human_closed_visit:["review","Visit already closed","Manual review required","The existing visit is closed; a new booking requires human review."],
 human_urgent:["review","Urgent safety concern","Urgent review","Possible electrical hazard. Stop using the appliance; disconnect only if safe. Urgent human review is required."],
 human_unavailable:["review","Customer unavailable","Manual review required","The original slot was released. A new visit must be arranged manually."],
 human_unknown_question:["review","Answer unavailable","Manual review required","The requested answer could not be verified. No quote or schedule was invented."],
 human_unclear:["review","Details need clarification","Manual review required","Required details are missing or ambiguous. No dispatch has been confirmed."],
 human_slot_full:["review","Preferred slot unavailable","Manual review required","The requested slot is full. The booking is held for alternative scheduling."],
 no_answer:["review","No answer","Manual review required","No visit confirmation was recorded."],
 idle_timeout:["review","Session timed out","Manual review required","The customer did not respond before the session ended."],
 budget_exhausted:["review","Session limit reached","Manual review required","The conversation reached its safe processing limit."],
 repeated_off_topic:["review","Conversation ended","Manual review required","The conversation could not return to the repair-visit task."],
 invalid_retry_exhausted:["review","Invalid selection","Manual review required","The retry limit was reached."],
 explicit_cancel:["review","Cancellation requested","Review outcome","The call recorded a cancellation request. Check the recorded visit outcome."]
});
function safeReason(value,fallback){
 return typeof value==="string"&&value.trim()&&!/^[\s]*[\[{]/.test(value)&&!(/^[a-z0-9_]+$/.test(value))?value:fallback;
}
function outcomeFor(r){
 const result=r?.graph_result||{},special=["idle_timeout","budget_exhausted","repeated_off_topic","invalid_retry_exhausted"],code=special.includes(r?.reason)?r.reason:(result.decision||r?.reason||"closed");
 const copy=Object.hasOwn(OUTCOME_COPY,code)?OUTCOME_COPY[code]:["review","Session closed","Review outcome","The conversation ended. Check the call history for the recorded outcome."];
 const [state,title,badge,reason]=copy;
 return {state,title,badge,reason,reply:safeReason(r?.spoken_reply||result.reason,reason),replacement:typeof result.replacement==="string"?result.replacement:null};
}
function showOutcome(r){
 const o=outcomeFor(r),box=$("decision");
 box.className="decision outcome outcome-"+o.state;box.dataset.state=o.state;
 const heading=el("div",undefined,"outcome-heading"),label=el("span","VISIT OUTCOME","outcome-label"),title=el("strong",o.title,"outcome-title"),left=el("div");
 left.append(label,title);heading.append(left,el("span",o.badge,"outcome-badge"));
 box.replaceChildren(heading,el("p",o.reason,"outcome-reason"));
 if(o.replacement){const row=el("div",undefined,"outcome-replacement");row.append(el("span","Waitlist replacement"),el("b",o.replacement));box.append(row)}
 box.append(el("small","Audit details are available in Calls & sessions.","outcome-audit"));
 return o;
}
function pendingOutcome(){const box=$("decision");box.className="decision";delete box.dataset.state;box.textContent="Awaiting customer response."}
function chatMessage(role,text){const box=$("chat");box.querySelector(".chat-empty")?.remove();const item=el("div",undefined,"message "+role),body=el("div",text,"body");item.append(el("small",role==="agent"?"ShiftRelay agent":"Customer"),body);box.append(item);box.scrollTop=box.scrollHeight;return body}
function setCallActive(active){$("session-caption").textContent=active?"Session active":"Session completed";$("start-voice").disabled=active;$("start-call").disabled=active;$("voice-turn").disabled=!active;if(!active&&liveVoice)stopLiveVoice();$("end-call").disabled=!active;$("submit").disabled=!active;$("details").disabled=!active;$("no-answer").disabled=!active;$("visit").disabled=active;$("lang").disabled=active;configureSpeechControls()}
function confirmVoiceConsent(){if($("voice-consent").checked)return true;if(!window.confirm("Allow automatic transcription and sending of your microphone responses? Hosted mode uses Groq Whisper; browser recognition otherwise. Use only your own consented/mock audio."))return false;$("voice-consent").checked=true;return true}
async function activateVoice(){if(!confirmVoiceConsent())return false;liveVoice=true;livePhase="connecting";$("speak-enabled").checked=true;try{liveStatus("Allow microphone access…");await prepareLiveMic();return true}catch(e){stopLiveVoice();liveStatus("Microphone access failed: "+e.message);showError(e);return false}}
$("start-voice").onclick=async()=>{if(ctx.active)return;if(!ctx.connected){toast("Connect your workspace first.",true);return}$("start-voice").disabled=true;if(!await activateVoice()){$("start-voice").disabled=false;return}liveStatus("Connecting voice session…");await $("start-call").onclick();if(!ctx.active)stopLiveVoice()};
$("voice-turn").onclick=async()=>{if(!ctx.active||turnInFlight)return;if(liveRecording?.state==="recording"){liveForceSend=true;liveRecording.stop();return}if(livePhase==="listening"&&recognition){try{recognition.stop()}catch{}return}if(!await activateVoice())return;++speechRun;if(promptAudio){promptAudio.pause();promptAudio=null}if(window.speechSynthesis)window.speechSynthesis.cancel();livePhase="idle";await listenNext()};
$("start-call").onclick=async()=>{try{requireConnection();if(!$("visit").value)throw Error("Select an open mock visit.");const r=await api("/v1/conversation/start",{method:"POST",body:JSON.stringify({visit_id:$("visit").value,language:$("lang").value})});ctx.active=r.session_id;ctx.turns=0;$("chat").replaceChildren();const caption=chatMessage("agent",r.prompt);$("call-state").textContent="Conversation active";$("conversation-meta").textContent="Live bounded session · "+r.language.toUpperCase();$("turn-counter").textContent="0 / "+r.max_turns+" turns";pendingOutcome();setCallActive(true);speak(r.prompt,ctx.active,liveVoice?caption:null);$("details").focus()}catch(e){showError(e)}};
let turnInFlight=false;
async function sendTurn(text){
 if(turnInFlight)return;
 if(!ctx.active)throw Error("Start a conversation first.");
 const sid=ctx.active;turnInFlight=true;if(liveRecording){liveSerial++;stopLiveCapture()}$("submit").disabled=true;$("no-answer").disabled=true;$("end-call").disabled=true;$("voice-turn").disabled=true;
 try{chatMessage("customer",text||"(no answer)");const r=await api("/v1/conversation/"+encodeURIComponent(sid)+"/turn",{method:"POST",body:JSON.stringify({text:text||null})});ctx.turns++;
 if(r.action==="stop"||r.action==="already_closed"){const outcome=showOutcome(r);chatMessage("agent",outcome.reason);speak(outcome.reply,sid);$("call-state").textContent="Session closed";$("conversation-meta").textContent="Outcome · "+outcome.title;ctx.active=null;setCallActive(false)}
 else{const reply=[r.answer,r.prompt].filter(Boolean).join(" ");const caption=chatMessage("agent",reply||"Continue");speak(reply,sid,liveVoice?caption:null);$("conversation-meta").textContent="Active · "+formatValue(r.action)}
 $("turn-counter").textContent=ctx.turns+" turns";$("details").value="";await refreshAll().catch(()=>{});
 }catch(e){chatMessage("agent","Unable to process that request. "+e.message);showError(e);if(liveVoice){livePhase="idle";liveStatus("That request failed. Tap Talk to agent to retry.")}}finally{turnInFlight=false;$("submit").disabled=!ctx.active;$("no-answer").disabled=!ctx.active;$("end-call").disabled=!ctx.active;$("voice-turn").disabled=!ctx.active||["connecting","transcribing"].includes(livePhase)}
}
$("submit").onclick=()=>sendTurn($("details").value.trim()).catch(showError);$("details").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey&&ctx.active){e.preventDefault();sendTurn($("details").value.trim()).catch(showError)}});
document.querySelectorAll("[data-fill]").forEach(b=>b.onclick=()=>{if(!ctx.active){toast("Start a conversation first",true);return}$("details").value=b.dataset.fill;$("details").focus()});
$("no-answer").onclick=()=>sendTurn(null).catch(showError);
$("end-call").onclick=async()=>{if(!ctx.active||turnInFlight)return;stopLiveVoice();try{const r=await api("/v1/conversation/"+encodeURIComponent(ctx.active)+"/end",{method:"POST"});const outcome=showOutcome(r);chatMessage("agent",outcome.reason);speak(outcome.reply);$("call-state").textContent="Session closed";$("conversation-meta").textContent="Outcome · "+outcome.title;ctx.active=null;setCallActive(false);await refreshAll()}catch(e){showError(e)}};
async function transcribeAudio(file,{fileUpload=false}={}){
 if(!ctx.connected){$("speech-status").textContent="Connect your workspace before transcribing.";return}
 if(!ctx.health.transcription_enabled){$("speech-status").textContent="Audio transcription provider is unavailable.";return}
 if(!fileUpload&&!ctx.active){$("speech-status").textContent="Start a conversation before dictating.";return}
 if(uploadBusy)return;
 const sid=ctx.active,workspace=ctx.key;
 const ext=(file.name||"").split(".").pop().toLowerCase();
 const mediaTypes={wav:"audio/wav",mp3:"audio/mpeg",m4a:"audio/mp4",mp4:"audio/mp4",ogg:"audio/ogg",webm:"audio/webm",flac:"audio/flac"};
 const aliases={"audio/x-m4a":"audio/mp4","audio/mp3":"audio/mpeg","audio/wave":"audio/wav","audio/x-flac":"audio/flac"};
 const raw=(file.type||"").split(";")[0].toLowerCase();const media=aliases[raw]||(["","application/octet-stream","video/mp4"].includes(raw)?mediaTypes[ext]:raw);
 if(!["audio/webm","audio/ogg","audio/wav","audio/x-wav","audio/mp4","audio/mpeg","audio/flac"].includes(media)){$("speech-status").textContent="Unsupported audio type. Choose WAV, MP3, M4A, WebM, Ogg or FLAC.";return}
 if(file.size>(ctx.health.public_mode?2000000:5000000)){$("speech-status").textContent="Audio clip too large. Choose a shorter clip (max 2 MB in hosted mode).";return}

 const consent=fileUpload?$("file-consent").checked:window.confirm("Transcribe this mock or consented voice clip? Hosted mode sends this short audio to Groq Whisper for speech recognition. It is not saved in ShiftRelay.");
 if(!consent){$("speech-status").textContent=fileUpload?"Check the selected-file transcription consent first. Audio was not sent.":"Audio was not sent.";return}
 uploadBusy=true;$("transcribe").disabled=true;$("speech-status").textContent="Transcribing audio…";
 try{const r=await api("/v1/transcribe/"+$("lang").value,{method:"POST",headers:{"Content-Type":media,"X-Audio-Consent":"confirmed"},body:file});
 if(ctx.key!==workspace||(!fileUpload&&ctx.active!==sid))return;$("details").value=r.transcript||"";if(fileUpload){$("audio-preview").hidden=false;$("audio-transcript").value=r.transcript||""}$("speech-status").textContent=r.transcript?(ctx.active?"Transcript captured. Review and correct it before sending.":"Transcript captured. Start a text conversation to send it when ready."):"No speech detected. Try again or type your response.";if(ctx.active)$("details").focus()
 }catch(e){$("speech-status").textContent="Could not transcribe: "+e.message;showError(e)}finally{uploadBusy=false;$("transcribe").disabled=!ctx.connected||!ctx.health.transcription_enabled||!$("recording").files.length}
}
function stopMic(){if(micRecorder&&micRecorder.state==="recording")micRecorder.stop()}
$("mic").onclick=async()=>{
 if(liveVoice){stopLiveVoice();}if(!ctx.active)return;if(micRecorder&&micRecorder.state==="recording"){stopMic();return}
 if(ctx.health.transcription_enabled&&navigator.mediaDevices?.getUserMedia&&window.MediaRecorder){
  micBusy=true;$("mic").disabled=true;
  try{micSession=ctx.active;micStream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
   if(ctx.active!==micSession){micStream.getTracks().forEach(t=>t.stop());return}
   const types=["audio/webm;codecs=opus","audio/ogg;codecs=opus","audio/mp4"];const type=types.find(t=>MediaRecorder.isTypeSupported(t));micRecorder=type?new MediaRecorder(micStream,{mimeType:type}):new MediaRecorder(micStream);micChunks=[];
   micRecorder.ondataavailable=e=>{if(e.data.size)micChunks.push(e.data)};
   micRecorder.onerror=()=>{$("speech-status").textContent="Recording failed. Type your response."};
   micRecorder.onstop=async()=>{clearTimeout(micTimeout);micStream.getTracks().forEach(t=>t.stop());const blob=new Blob(micChunks,{type:micRecorder.mimeType||"audio/webm"});const sid=micSession;micRecorder=null;micStream=null;micChunks=[];micSession=null;$("mic").textContent="Dictate";if(sid&&ctx.active===sid&&blob.size)await transcribeAudio(blob);micBusy=false;$("mic").disabled=!ctx.active};
   micRecorder.start();$("mic").textContent="Stop recording";$("speech-status").textContent="Listening… click Stop recording when done (15 second limit).";micTimeout=setTimeout(stopMic,15000);
  }catch(e){if(micStream)micStream.getTracks().forEach(t=>t.stop());micRecorder=null;$("speech-status").textContent="Microphone unavailable: "+e.message;showError(e)}
  finally{micBusy=false;$("mic").disabled=!ctx.active}
  return
 }
 const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!Speech){$("speech-status").textContent="No microphone transcription support. Type your response.";return}
 try{recognition=new Speech();recognition.lang=$("lang").value==="hi"?"hi-IN":"en-IN";recognition.interimResults=false;recognition.maxAlternatives=1;recognition.onstart=()=>{$("speech-status").textContent="Listening…";$("mic").disabled=true};recognition.onresult=e=>{$("details").value=e.results[0][0].transcript;$("speech-status").textContent="Transcript captured; review before sending."};recognition.onerror=e=>$("speech-status").textContent="Dictation error: "+e.error;recognition.onend=()=>{$("mic").disabled=!ctx.active};recognition.start()}catch(e){showError(e)}
};
$("audio-file-button").onclick=()=>{$("recording").click()};
$("recording").onchange=()=>{
 const selected=$("recording").files[0];configureSpeechControls();$("file-transcription-panel").hidden=!selected;$("file-consent").checked=false;$("audio-preview").hidden=true;$("audio-transcript").value="";
 if(selected){$("selected-audio-name").textContent=selected.name.slice(0,100);$("speech-status").textContent="File selected. Check consent and click Transcribe to preview the text."}
};
$("transcribe").onclick=async()=>{const file=$("recording").files[0];if(!file)return toast("Choose an audio file first.",true);await transcribeAudio(file,{fileUpload:true})};

async function loadCalls(){const [c,s]=await Promise.all([api("/v1/calls"),api("/v1/conversations")]);$("call-count").textContent=c.items.length;$("calls-list").replaceChildren(table(c.items,[["visit_id","Visit"],["decision","Outcome","tag"],["timestamp","Time","date"]],async row=>{try{$("call-evidence").textContent=pretty(await api("/v1/calls/"+encodeURIComponent(row.event_id)))}catch(e){showError(e)}}));$("sessions-list").replaceChildren(table(s.items,[["visit_id","Visit"],["status","Status","tag"],["turns","Turns"],["terminal_reason","End reason"]],async row=>{try{$("call-evidence").textContent=pretty(await api("/v1/conversation/"+encodeURIComponent(row.session_id)))}catch(e){showError(e)}}))}
$("reload-calls").onclick=()=>loadCalls().catch(showError);
async function loadKnowledge(){const r=await api("/v1/knowledge");const w=$("knowledge-list");w.replaceChildren();r.items.forEach(x=>{const div=el("div");div.append(el("b",x.id),el("p",x.answer),el("small",x.keywords.join(" · ")));if(x.id.startsWith("CUSTOM-")){const b=el("button","Remove","text-btn");b.onclick=async()=>{try{await api("/v1/knowledge/"+encodeURIComponent(x.id),{method:"DELETE"});await loadKnowledge();toast("Custom FAQ removed")}catch(e){showError(e)}};div.append(b)}w.append(div)})}
$("kb-add").onclick=async()=>{try{requireConnection();const keywords=$("kb-keywords").value.split(",").map(x=>x.trim()).filter(Boolean);await api("/v1/knowledge",{method:"POST",body:JSON.stringify({keywords,answer:$("kb-answer").value})});$("kb-keywords").value="";$("kb-answer").value="";await loadKnowledge();toast("Workspace FAQ added")}catch(e){showError(e)}};
$("kb-search").onclick=async()=>{try{requireConnection();const r=await api("/v1/knowledge/search",{method:"POST",body:JSON.stringify({text:$("kb-query").value})});$("kb-result").textContent=r.answer+(r.faq_id?"\nSource: "+r.faq_id:"")}catch(e){showError(e)}};
$("coverage").onclick=async()=>{try{requireConnection();const r=await api("/v1/shift-coverage/"+Number($("seed").value));const w=$("coverage-result");w.replaceChildren();Object.entries(r).forEach(([k,v])=>{const c=el("article",undefined,"card");c.append(el("h3",formatValue(k)),el("div",v.safe_covered+" / "+v.total_shifts,"big-num"));const bar=el("div",undefined,"bar"),span=el("span");span.style.width=(100*v.safe_covered/v.total_shifts)+"%";bar.append(span);c.append(bar,el("p",v.unsafe+" unsafe · "+v.human_queue.length+" require human review","muted"));w.append(c)})}catch(e){showError(e)}};
function rootUrl(){return location.origin+ctx.base}
function renderKey(){if(!ctx.integrations)return;$("api-base").textContent=rootUrl();$("api-key-view").textContent=ctx.reveal?ctx.key:"••••••••••••••••";$("hook-url").textContent=rootUrl()+ctx.integrations.webhook.endpoint;$("hook-secret-view").textContent=ctx.revealHook?ctx.integrations.webhook.secret:"••••••••••••••••";$("reveal-key").textContent=ctx.reveal?"Hide":"Reveal";$("reveal-hook").textContent=ctx.revealHook?"Hide":"Reveal"}
function snippets(){
 const b=rootUrl(),key="YOUR_API_KEY",payload='{"visit_id":"V01","language":"en"}';
 return {
 curl:`# Create public isolated workspace first (hosted mode):\ncurl -X POST ${location.origin}/sandbox/new\n# Use returned base_path and api_key. Example start call:\ncurl -X POST ${b}/v1/conversation/start \\\n  -H "Authorization: Bearer ${key}" \\\n  -H "Content-Type: application/json" \\\n  -d '${payload}'\n# Then POST /v1/conversation/{session_id}/turn with {"text":"1"}.`,
 js:`const base = "${b}";\nconst headers = {"Authorization":"Bearer ${key}", "Content-Type":"application/json"};\nconst call = await (await fetch(base+"/v1/conversation/start",{method:"POST",headers,body:JSON.stringify({visit_id:"V01",language:"en"})})).json();\nconst turn = await (await fetch(base+"/v1/conversation/"+call.session_id+"/turn",{method:"POST",headers,body:JSON.stringify({text:"1"})})).json();\nconsole.log(turn);`,
 python:`import requests\nbase = "${b}"\nheaders = {"Authorization":"Bearer ${key}"}\ncall = requests.post(base+"/v1/conversation/start",headers=headers,json={"visit_id":"V01","language":"en"}).json()\nturn = requests.post(base+"/v1/conversation/"+call["session_id"]+"/turn",headers=headers,json={"text":"1"}).json()\nprint(turn)`,
 webhook:`import hmac, hashlib, time, json, requests\nsecret = "YOUR_WEBHOOK_SECRET"\nbody = json.dumps({"event_id":"provider-unique-id","visit_id":"V02","choice":"2","detail":""}, separators=(",",":")).encode()\nts = str(int(time.time()))\nsignature = "sha256=" + hmac.new(secret.encode(),ts.encode()+b"."+body,hashlib.sha256).hexdigest()\nrequests.post("${b}/v1/webhooks/inbound",data=body,headers={"Content-Type":"application/json","X-ShiftRelay-Timestamp":ts,"X-ShiftRelay-Signature":signature}).raise_for_status()`
 }
}
function renderSnippet(){$("snippet").textContent=snippets()[ctx.snippet];document.querySelectorAll("[data-snippet]").forEach(b=>b.classList.toggle("active",b.dataset.snippet===ctx.snippet))}
document.querySelectorAll("[data-snippet]").forEach(b=>b.onclick=()=>{ctx.snippet=b.dataset.snippet;renderSnippet()});
async function copy(text){if(!text)throw Error("Connect your workspace first.");if(navigator.clipboard)await navigator.clipboard.writeText(text);else throw Error("Clipboard is unavailable in this browser.");toast("Copied to clipboard")}
$("reveal-key").onclick=()=>{ctx.reveal=!ctx.reveal;renderKey()};$("reveal-hook").onclick=()=>{ctx.revealHook=!ctx.revealHook;renderKey()};
$("copy-key").onclick=()=>copy(ctx.key).catch(showError);$("copy-base").onclick=()=>copy(rootUrl()).catch(showError);$("copy-hook").onclick=()=>copy(rootUrl()+"/v1/webhooks/inbound").catch(showError);$("copy-hook-secret").onclick=()=>copy(ctx.integrations?.webhook.secret).catch(showError);$("copy-code").onclick=()=>copy(snippets()[ctx.snippet]).catch(showError);
const endpoints=[["GET","/v1/agent"],["PATCH","/v1/agent"],["GET","/v1/metrics"],["GET","/v1/visits"],["POST","/v1/conversation/start"],["POST","/v1/conversation/{id}/turn"],["POST","/v1/conversation/{id}/end"],["GET","/v1/conversations"],["POST","/v1/call-events"],["GET","/v1/calls"],["GET","/v1/schedule"],["GET","/v1/human-review"],["GET","/v1/knowledge"],["POST","/v1/knowledge"],["POST","/v1/webhooks/inbound"],["GET","/v1/webhooks/events"],["GET","/v1/openapi"]];
endpoints.forEach(([m,p])=>{const d=el("div");d.append(el("span",m),el("code",p));$("endpoint-list").append(d)});
async function loadIntegrations(){ctx.integrations=await api("/v1/integrations");renderKey();renderSnippet();await loadFeed()}
async function loadFeed(){const r=await api("/v1/webhooks/events");$("event-feed").replaceChildren(table(r.items.map(x=>({...x,visit_id:x.data.visit_id,decision:x.data.decision})),[["type","Event type"],["visit_id","Visit"],["decision","Decision","tag"],["created_at","Time","date"]]))}
$("reload-feed").onclick=()=>loadFeed().catch(showError);
$("download-openapi").onclick=async()=>{try{requireConnection();const obj=await api("/v1/openapi");const u=URL.createObjectURL(new Blob([pretty(obj)],{type:"application/json"}));const a=el("a");a.href=u;a.download="shiftrelay-openapi.json";a.click();URL.revokeObjectURL(u);toast("OpenAPI downloaded")}catch(e){showError(e)}};
$("trigger-hook").onclick=async()=>{try{requireConnection();if(!ctx.integrations)await loadIntegrations();const b=$("trigger-hook");b.disabled=true;try{const body=JSON.stringify({event_id:crypto.randomUUID().replaceAll("-",""),visit_id:$("hook-visit").value,choice:"1",detail:$("hook-detail").value});const ts=String(Math.floor(Date.now()/1000));const enc=new TextEncoder();const k=await crypto.subtle.importKey("raw",enc.encode(ctx.integrations.webhook.secret),{name:"HMAC",hash:"SHA-256"},false,["sign"]);const signature=Array.from(new Uint8Array(await crypto.subtle.sign("HMAC",k,enc.encode(ts+"."+body)))).map(n=>n.toString(16).padStart(2,"0")).join("");const r=await api("/v1/webhooks/inbound",{method:"POST",headers:{"X-ShiftRelay-Timestamp":ts,"X-ShiftRelay-Signature":"sha256="+signature},body});$("hook-response").textContent=pretty(r);await refreshAll();toast("Signed callback processed and audited")}finally{b.disabled=false}}catch(e){$("hook-response").textContent=e.message;showError(e)}};
async function phoneStatus(){
 try{const r=await fetch("/twilio/status",{cache:"no-store"});if(!r.ok)throw Error();const d=await r.json();$("phone-status").textContent=d.outbound_enabled?"Test available":d.configured?"Awaiting one-time code":"Not configured";$("phone-test").disabled=!d.outbound_enabled}
 catch{$("phone-status").textContent="Local demo only";$("phone-test").disabled=true}
}
$("phone-test").onclick=async()=>{const b=$("phone-test"),phone=$("test-phone").value.trim(),code=$("phone-code").value.trim();if(!/^\+[1-9]\d{7,14}$/.test(phone)||!code||!$("phone-consent").checked){$("phone-result").textContent="Enter your approved E.164 number, access code, and consent.";return}
 b.disabled=true;
 try{const r=await fetch("/twilio/test-call",{method:"POST",headers:{"Authorization":"Bearer "+code,"Content-Type":"application/json"},body:JSON.stringify({phone,consent:true})});const d=await r.json();$("phone-result").textContent=r.ok?(d.accepted?"Carrier accepted your call request: "+d.status:"Call not accepted: "+d.status+(d.carrier_code?" ("+d.carrier_code+")":"")):(typeof d.detail==="string"?d.detail:"Request rejected.");$("phone-code").value=""}
 catch{$("phone-result").textContent="Result uncertain; do not retry automatically."}finally{phoneStatus()}
};
phoneStatus();bootstrap();
