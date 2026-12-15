#!/usr/bin/env python3
"""WEB CONTROL - real hardware from any browser on the same Wi-Fi.

The trained NLU server (nlu_server.py, port 8000) is UNTOUCHED - this is a
second small FastAPI app on port 8080 that imports demo_agent.handle():
same model, same devices, same OLED mirror, same piper voice.

Run on the Pi:
    sudo python3 web_control.py            # sudo because GPIO needs it
Then from ANY phone/laptop on the same Wi-Fi:
    http://192.168.1.79:8080
Buttons send commands through the FULL pipeline (model -> devices -> voice),
so a tap on the phone clicks the real relay. The page is phone-first CSS.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_agent                                  # noqa: E402  (the whole brain)
from fastapi import FastAPI                        # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse  # noqa: E402
import uvicorn                                     # noqa: E402

app = FastAPI(title="Momo - smart home assistant")

QUICK = [("Lights ON", "turn on the room light"), ("Lights OFF", "turn off the room light"),
         ("Fan ON", "turn on the room fan"), ("Fan OFF", "turn off the room fan"),
         ("Mood RED", "make the mood light red"), ("Mood BLUE", "make the mood light blue"),
         ("Anyone here?", "is anyone in the room?"), ("Temperature", "what's the temperature?"),
         ("Play music", "play my favorite genre of music"), ("Rain sounds", "play rain sounds"),
         ("Goodnight", "goodnight I am going to sleep"), ("Good morning", "good morning"),
         ("Status", "status"), ("Calendar", "what's on my calendar?")]

PAGE = """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Momo — smart home</title><style>
body{font-family:system-ui;margin:0;background:#0f172a;color:#e2e8f0}
h1{font-size:1.1rem;padding:14px 16px 4px;margin:0}
#say{padding:0 16px 10px;color:#94a3b8;font-size:.9rem;min-height:2.4em}
#say b{color:#34d399}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:0 16px}
button{padding:14px 8px;font-size:.95rem;border:0;border-radius:10px;background:#1e293b;color:#e2e8f0}
button:active{background:#334155}
input{width:100%;box-sizing:border-box;padding:14px;font-size:1rem;border-radius:10px;border:0;margin:14px 16px 8px;width:calc(100% - 32px)}
#send{display:block;margin:0 16px;width:calc(100% - 32px);background:#0d9488;font-weight:700}
#log{padding:12px 16px;font-family:ui-monospace;font-size:.75rem;color:#64748b;white-space:pre-wrap}
</style></head><body>
<h1>MOMO <span style="color:#34d399">at your service</span></h1>
<div id="say">say or tap something — Momo is listening</div>
<div class="grid" id="q"></div>
<input id="t" placeholder="...or type a command">
<button id="send" onclick="go(document.getElementById('t').value)">SEND</button>
<div id="log"></div>
<script>
const q=%QUICK%;
const g=document.getElementById('q');
q.forEach(([label,text])=>{const b=document.createElement('button');b.textContent=label;
 b.onclick=()=>go(text);g.appendChild(b);});
async function go(text){
 if(!text.trim())return;
 document.getElementById('say').innerHTML='<b>...</b>';
 const r=await fetch('/cmd',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({text})}).then(x=>x.json());
 const safe=document.createElement('span');
 safe.textContent=r.reply||'error';
 document.getElementById('say').innerHTML='<b>assistant:</b> ';
 document.getElementById('say').appendChild(safe);
 document.getElementById('log').textContent+=`> ${text}\\n[model] ${r.intent}\\n${r.reply}\\n`;
 document.getElementById('t').value='';
}
</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def home():
    import json
    return PAGE.replace("%QUICK%", json.dumps(QUICK))


@app.post("/cmd")
async def cmd(body: dict):
    text = str(body.get("text", "")).strip()
    if not text:
        return JSONResponse({"reply": "empty command", "intent": "-"})
    if text.lower() in ("quit", "exit"):
        return JSONResponse({"reply": "the web keeps me alive, sir", "intent": "-"})
    intents, replies = [], []
    for step in demo_agent.split_steps(text):          # multi-step: "light on and add gym at 6"
        intent, reply = demo_agent.handle(step, session="web")
        intents.append(intent)
        replies.append(reply if reply is not None else demo_agent.unknown_reply())
    reply = " ".join(replies)
    demo_agent.tv(reply)
    return JSONResponse({"reply": reply, "intent": " + ".join(intents)})


@app.get("/health")
def health():
    return {"ok": True, "mode": "Momo live hardware", "model": "nlu_server :8000"}


if __name__ == "__main__":
    demo_agent.start_reminders()                    # spoken calendar reminders on the Pi
    print(" web control on http://0.0.0.0:8080  (phone: http://<pi-ip>:8080)")
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")
