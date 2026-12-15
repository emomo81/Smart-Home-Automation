#!/usr/bin/env python3
# Breadboard wiring SVGs — final verified geometry.
# Header: 20 pair-rows at y=110..490 (20px apart); odd pins x=981, even x=1007, r=7.
# Odd pins approached from LEFT at row-y ending x=974; even pins from RIGHT via
# corridors x=1016/1022/1030 ending x=1014. Pills only on power pins.
W, H = 1160, 820
BOARD="#f7f8fa"; EDGE="#cfd6de"; HOLEC="#c3cad4"; CHAN="#e8ebef"
RED="#dc2626"; ORG="#ea580c"; BLK="#111827"; GRN="#16a34a"; PUR="#7c3aed"
MAG="#a21caf"; YEL="#b45309"; CYN="#0e7490"; TEAL="#0d9488"
DARK="#1f2937"; MUT="#64748b"; DOT="#94a3b8"
HALO='paint-order="stroke" stroke="#ffffff" stroke-width="3.5" stroke-linejoin="round"'
FF='font-family="system-ui,sans-serif"'

BX, BY, BW, BH = 60, 120, 780, 600
def cx(i): return 90 + 26*i
RY = {"tp":150, "tm":178, "bm":618, "bp":646}
ROWS = {"A":240,"B":270,"C":300,"D":330,"E":360,"F":420,"G":450,"H":480,"I":510,"J":540}
XO, XE = 981, 1007
def py(n): return 110 + 20*((n-1)//2)
def px(n): return XO if n % 2 else XE

def hole(x,y,r=3.4,c=HOLEC):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>'

def wire(pts,color,label=None,lx=None,ly=None,dash=False,anchor="end",fs=10.5,wid=None,tip=None):
    d=' stroke-dasharray="6 4"' if dash else ""
    ps=" ".join(f"{x},{y}" for x,y in pts)
    s=f'<polyline class="wire" points="{ps}" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"{d}/>'
    if label:
        s+=f'<text x="{lx}" y="{ly}" font-size="{fs}" fill="{color}" text-anchor="{anchor}" font-weight="700" {FF} {HALO}>{label}</text>'
    if wid:
        h=f'<polyline class="hit" points="{ps}" fill="none" stroke="transparent" stroke-width="14" stroke-linejoin="round" stroke-linecap="round" pointer-events="stroke"/>'
        return f'<g class="w" data-id="{wid}" data-tip="{tip or label or wid}">{s}{h}</g>'
    return s

def dotline(pts):
    return (f'<polyline points="{" ".join(f"{x},{y}" for x,y in pts)}" fill="none" stroke="{DOT}" '
            f'stroke-width="2" stroke-dasharray="2 4" stroke-linecap="round"/>')

def mod_box(x,y,w,h,title,sub="",top_pins=(),bot_pins=(),stub_dn=360):
    s=f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#ffffff" stroke="#475569" stroke-width="1.6"/>'
    ty = y + (30 if top_pins else 20)
    s+=f'<text x="{x+w/2}" y="{ty}" font-size="13" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>{title}</text>'
    if sub:
        s+=f'<text x="{x+w/2}" y="{ty+16}" font-size="10" fill="{MUT}" text-anchor="middle" {FF}>{sub}</text>'
    for px_,name in top_pins:
        s+=f'<line x1="{px_}" y1="{y}" x2="{px_}" y2="{y-12}" stroke="#475569" stroke-width="2"/>'
        s+=f'<text x="{px_}" y="{y+12}" font-size="8.5" font-weight="700" fill="#334155" text-anchor="middle" {FF}>{name}</text>'
    for px_,name in bot_pins:
        s+=f'<line x1="{px_}" y1="{y+h}" x2="{px_}" y2="{stub_dn}" stroke="#475569" stroke-width="2"/>'
        s+=f'<text x="{px_}" y="{y+h-8}" font-size="8.5" font-weight="700" fill="#334155" text-anchor="middle" {FF}>{name}</text>'
    return s

def res_v(x,y1,y2,label,dx=-9,wid=None,tip=None):
    m=(y1+y2)/2
    body=(f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{m-13}" stroke="#92400e" stroke-width="2"/>'
            f'<rect x="{x-6}" y="{m-13}" width="12" height="26" rx="3" fill="#fde68a" stroke="#b45309"/>'
            f'<line x1="{x}" y1="{m+13}" x2="{x}" y2="{y2}" stroke="#92400e" stroke-width="2"/>'
            f'<text x="{x+dx}" y="{m+4}" font-size="9.5" font-weight="700" fill="#92400e" text-anchor="{"end" if dx<0 else "start"}" {FF} {HALO}>{label}</text>')
    if wid:
        hit=f'<rect x="{x-9}" y="{y1-3}" width="18" height="{y2-y1+6}" fill="transparent" pointer-events="all"/>'
        return f'<g class="w" data-id="{wid}" data-tip="{tip}">{body}{hit}</g>'
    return body

def res_h(x1,x2,y,label,ly=None,wid=None,tip=None):
    m=(x1+x2)/2
    body=(f'<line x1="{x1}" y1="{y}" x2="{m-13}" y2="{y}" stroke="#92400e" stroke-width="2"/>'
            f'<rect x="{m-13}" y="{y-6}" width="26" height="12" rx="3" fill="#fde68a" stroke="#b45309"/>'
            f'<line x1="{m+13}" y1="{y}" x2="{x2}" y2="{y}" stroke="#92400e" stroke-width="2"/>'
            f'<text x="{m}" y="{ly if ly is not None else y-10}" font-size="9.5" font-weight="700" fill="#92400e" text-anchor="middle" {FF} {HALO}>{label}</text>')
    if wid:
        hit=f'<rect x="{x1-3}" y="{y-9}" width="{x2-x1+6}" height="18" fill="transparent" pointer-events="all"/>'
        return f'<g class="w" data-id="{wid}" data-tip="{tip}">{body}{hit}</g>'
    return body

def led_sym(xa,xk,y,color,label,wid=None,tip=None):
    m=(xa+xk)/2
    body=(f'<line x1="{xa}" y1="{y}" x2="{m-8}" y2="{y}" stroke="{color}" stroke-width="2"/>'
            f'<circle cx="{m}" cy="{y}" r="8" fill="{color}" stroke="#111827" stroke-width="1"/>'
            f'<line x1="{m+8}" y1="{y}" x2="{xk}" y2="{y}" stroke="{color}" stroke-width="2"/>'
            f'<text x="{m}" y="{y-12}" font-size="9.5" font-weight="800" fill="{color}" text-anchor="middle" {FF} {HALO}>{label}</text>')
    if wid:
        hit=f'<rect x="{xa-3}" y="{y-11}" width="{xk-xa+6}" height="22" fill="transparent" pointer-events="all"/>'
        return f'<g class="w" data-id="{wid}" data-tip="{tip}">{body}{hit}</g>'
    return body

def transistor_stage(colB,colE,colC):
    yJ = ROWS["J"]
    s=f'<rect x="{colB-8}" y="{yJ-44}" width="{colC-colB+16}" height="30" rx="13" fill="#1f2937"/>'
    s+=f'<text x="{(colB+colC)/2}" y="{yJ-49}" font-size="9.5" font-weight="700" fill="{DARK}" text-anchor="middle" {FF}>S8050 NPN</text>'
    for x_,t in ((colB,"B"),(colE,"E"),(colC,"C")):
        s+=f'<line x1="{x_}" y1="{yJ-14}" x2="{x_}" y2="{yJ}" stroke="#1f2937" stroke-width="2"/>'
        s+=f'<text x="{x_}" y="{yJ+15}" font-size="9.5" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>{t}</text>'
    return s

def buzzer(xm,yb,leg1x,leg2x):
    s=f'<circle cx="{xm}" cy="{yb}" r="20" fill="#111827"/>'
    s+=f'<circle cx="{xm}" cy="{yb}" r="7" fill="#374151"/>'
    s+=f'<text x="{xm}" y="{yb-28}" font-size="10" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>active buzzer</text>'
    s+=f'<text x="{leg1x}" y="{yb+34}" font-size="10" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>−</text>'
    s+=f'<text x="{leg2x}" y="{yb+34}" font-size="10" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>+</text>'
    return s

PIN_CLASS = {1:("#ea580c","3V3"),2:("#dc2626","5V"),4:("#dc2626","5V"),6:("#111827","GND"),
 9:("#111827","GND"),14:("#111827","GND"),17:("#ea580c","3V3"),20:("#111827","GND"),
 25:("#111827","GND"),30:("#111827","GND"),34:("#111827","GND"),39:("#111827","GND"),
 3:("#0d9488","I2C0-SDA"),5:("#0d9488","I2C0-SCL"),19:("#6b7280","SPI/I2C2"),21:("#6b7280","SPI/I2C3"),
 23:("#6b7280","SPI/I2C2"),24:("#6b7280","SPI CS"),26:("#6b7280","SPI/I2C3"),27:("#6b7280","I2C1"),
 28:("#6b7280","I2C1"),31:("#be185d","PWM"),32:("#be185d","PWM"),33:("#be185d","PWM"),
 35:("#be185d","PWM"),36:("#be185d","PWM"),37:("#be185d","PWM"),38:("#be185d","PWM"),
 7:("#16a34a","GPIO"),11:("#16a34a","GPIO"),12:("#16a34a","GPIO"),13:("#16a34a","GPIO"),
 15:("#16a34a","GPIO"),16:("#16a34a","GPIO"),18:("#16a34a","GPIO"),22:("#16a34a","GPIO"),
 29:("#16a34a","GPIO"),40:("#16a34a","GPIO"),
 8:("#9333ea","U7-TX"),10:("#9333ea","U7-RX")}

PIN_NAME = {1:"3.3V",2:"5V",3:"PB3 · I2C0-SDA",4:"5V",5:"PB2 · I2C0-SCL",6:"GND",7:"PL4 (wPi 2)",
 8:"PL6 · UART7-TX",9:"GND",10:"PL7 · UART7-RX",11:"PL9 (wPi 5)",12:"PL8 · UART8-TX",13:"PL12 (wPi 7)",
 14:"GND",15:"PK24 (wPi 8)",16:"PL5 (wPi 9)",17:"3.3V",18:"PK25 (wPi 10)",19:"PE2 · SPI3-MOSI",20:"GND",
 21:"PE3 · SPI3-MISO",22:"PD23",23:"PE1 · SPI3-CLK",24:"PE12 · SPI3-CS",25:"GND",26:"PE4 · I2C3-SDA",
 27:"PB5 · I2C1-SDA",28:"PB4 · I2C1-SCL",29:"PD0",30:"GND",31:"PD1 · PWM",32:"PD5 · PWM",33:"PD2 · PWM",
 34:"GND",35:"PD3 · PWM",36:"PD6 · PWM",37:"PD4 · PWM",38:"PD7 · PWM",39:"GND",40:"PL13"}

def header(pills):
    s=f'<text x="{(XO+XE)/2}" y="52" font-size="14" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>ORANGE PI 4 PRO</text>'
    s+=f'<text x="{(XO+XE)/2}" y="68" font-size="10" fill="{MUT}" text-anchor="middle" {FF}>40-pin header (top view · pin 1 has the square pad)</text>'
    for k in range(20):
        n1, n2 = 2*k+1, 2*k+2
        y = py(n1)
        for n,x in ((n1,XO),(n2,XE)):
            col,_t=PIN_CLASS.get(n,("#eef0f3",None))
            s+=f'<circle cx="{x}" cy="{y}" r="7" fill="{col}" stroke="#94a3b8" stroke-width="1"/>'
            numcol="#ffffff" if n in PIN_CLASS else "#334155"
            s+=f'<text x="{x}" y="{y+2.8}" font-size="8" font-weight="800" fill="{numcol}" text-anchor="middle" {FF}>{n}</text>'
        if n1 in pills:
            s+=f'<rect x="{XO-36}" y="{y-6}" width="26" height="12" rx="3" fill="{pills[n1][0]}"/>'
            s+=f'<text x="{XO-23}" y="{y+2.5}" font-size="8" font-weight="800" fill="#ffffff" text-anchor="middle" {FF}>{pills[n1][1]}</text>'
        if n2 in pills:
            s+=f'<rect x="{XE+10}" y="{y-6}" width="26" height="12" rx="3" fill="{pills[n2][0]}"/>'
            s+=f'<text x="{XE+23}" y="{y+2.5}" font-size="8" font-weight="800" fill="#ffffff" text-anchor="middle" {FF}>{pills[n2][1]}</text>'
        s+=f'<text x="{XO-40}" y="{y+2.8}" font-size="8.2" fill="{MUT}" text-anchor="end" {FF} {HALO}>{PIN_NAME[n1]}</text>'
        s+=f'<text x="{XE+42}" y="{y+2.8}" font-size="8.2" fill="{MUT}" text-anchor="start" {FF} {HALO}>{PIN_NAME[n2]}</text>'
    s+=f'<rect x="{XO-10}" y="{py(1)-10}" width="20" height="20" fill="none" stroke="#111827" stroke-width="1.4" stroke-dasharray="3 2"/>'
    return s

def board(top_lbl,top_col,bot_lbl,bot_col):
    s=f'<rect x="{BX}" y="{BY}" width="{BW}" height="{BH}" rx="10" fill="{BOARD}" stroke="{EDGE}" stroke-width="2"/>'
    s+=f'<rect x="{BX+18}" y="372" width="{BW-36}" height="30" rx="4" fill="{CHAN}"/>'
    for key,col in (("tp",top_col),("tm","#2563eb"),("bm","#2563eb"),("bp",bot_col)):
        s+=f'<line x1="76" y1="{RY[key]}" x2="806" y2="{RY[key]}" stroke="{col}" stroke-width="4" opacity="0.45"/>'
    for i in range(28):
        s+=hole(cx(i),RY["tp"])+hole(cx(i),RY["tm"])+hole(cx(i),RY["bm"])+hole(cx(i),RY["bp"])
        for rname in ("A","B","C","D","E","F","G","H","I","J"):
            s+=hole(cx(i),ROWS[rname])
    for lbl,yy,col in ((top_lbl,140,top_col),("GND",174,"#2563eb"),("GND",614,"#2563eb"),(bot_lbl,648,bot_col)):
        s+=f'<text x="76" y="{yy}" font-size="10" font-weight="800" fill="{col}" text-anchor="start" {FF} {HALO}>{lbl}</text>'
    s+=f'<text x="806" y="712" font-size="10" fill="{MUT}" text-anchor="end" {FF} {HALO}>830-point breadboard (top view)</text>'
    return s

def legend(items):
    s=f'<rect x="60" y="748" width="1040" height="52" rx="8" fill="#f1f5f9" stroke="{EDGE}"/>'
    for rowi,row in enumerate((items[:4],items[4:])):
        x=84; y=764+rowi*22
        for col,txt in row:
            s+=f'<line x1="{x}" y1="{y-4}" x2="{x+26}" y2="{y-4}" stroke="{col}" stroke-width="4" stroke-linecap="round"/>'
            s+=f'<text x="{x+32}" y="{y}" font-size="10.5" fill="{DARK}" {FF}>{txt}</text>'
            x+=32+int(7.1*len(txt))+24
    return s

def warning():
    return (f'<rect x="60" y="52" width="700" height="42" rx="8" fill="#fef2f2" stroke="#fca5a5"/>'
        f'<text x="74" y="70" font-size="11.5" font-weight="800" fill="#b91c1c" {FF}>⚠  ALL GPIO pins are 3.3 V logic. Never let the red 5 V rail touch pins 1/17 or any GPIO.</text>'
        f'<text x="74" y="87" font-size="10" fill="#b91c1c" {FF}>Wire everything with the Pi unplugged. Modules take power FROM the Pi — never inject external power into the rails.</text>')

def title(txt,sub):
    return (f'<text x="60" y="22" font-size="18" font-weight="800" fill="{DARK}" {FF}>{txt}</text>'
            f'<text x="60" y="42" font-size="10.5" fill="{MUT}" {FF}>{sub}</text>')

CB, CE, CC = cx(21), cx(22), cx(23)      # transistor B/E/C columns (636/662/688)
BM1, BM2 = cx(23), cx(24)                # buzzer − shares C column, + two columns right

def buzzer_wires():
    return (wire([(BM1,452),(BM1,526)],"#111827",wid="buzz-neg",tip="buzzer − leg → transistor collector (C) column")
          + wire([(BM2,452),(BM2,646)],ORG,wid="buzz-pos",tip="buzzer + leg → orange rail (3.3 V)")
          + wire([(CE,540),(CE,618)],BLK,wid="buzz-emitter",tip="transistor emitter (E) → GND rail"))

def xiao_note_p7():
    return (f'<rect x="884" y="556" width="256" height="106" rx="8" fill="#f0fdf4" stroke="#86efac"/>'
        f'<text x="898" y="576" font-size="10.5" font-weight="800" fill="#166534" {FF}>XIAO ESP32-S3 SENSE — no wires needed</text>'
        f'<text x="898" y="594" font-size="9.5" fill="#166534" {FF}>USB-C → any USB-A port on the Pi.</text>'
        f'<text x="898" y="610" font-size="9.5" fill="#166534" {FF}>Onboard mic + camera capture your voice;</text>'
        f'<text x="898" y="626" font-size="9.5" fill="#166534" {FF}>ground is shared automatically via USB.</text>'
        f'<text x="898" y="644" font-size="9.5" fill="#166534" {FF}>Flash it with the XIAO firmware first.</text>')

# ================= PROJECT 7 =================
def svg_p7():
    pills={1:(ORG,"3V3"),2:(RED,"5V"),9:(BLK,"GND")}
    s=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" class="wiring" data-diagram="p7" {FF}>'
    s+=f'<rect width="{W}" height="{H}" fill="#ffffff"/>'
    s+=title("PROJECT #7 · VOICE SMART HOME ASSISTANT — core build: relay + buzzer",
             "Orange Pi 4 Pro (Allwinner A733) · 5 V relay (pin 11, active-low) · active buzzer (pin 15 via S8050) · XIAO ESP32-S3 Sense on USB · radar + DHT11 senses = build 7B")
    s+=warning()
    s+=board("+5V",RED,"+3.3V",ORG)
    s+=header(pills)
    # --- feeds
    s+=wire([(1007,117),(1007,120),(906,120),(906,132),(800,132),(800,150)],RED,"5V feed · pin 2",890,116, wid="feed-5v",tip="Pi pin 2 (5 V) → top red rail (relay coil)")
    s+=wire([(981,190),(966,190),(966,203),(830,203),(830,178)],BLK,"GND · pin 9",892,245,anchor="start",fs=9, wid="feed-gnd6",tip="Pi pin 9 (GND) → top blue rail — pin 6 is taken by your case fan")
    s+=wire([(981,103),(981,96),(856,96),(856,560),(760,560),(760,646)],ORG,"3.3V feed · pin 1",886,92,anchor="start", wid="feed-1",tip="Pi pin 1 (3.3 V) → bottom orange rail (buzzer + leg)")
    s+=wire([(1007,237),(1016,237),(1016,500),(872,500),(872,618),(806,618)],BLK,"GND feed · pin 14",934,496, wid="feed-14",tip="Pi pin 14 (GND) → bottom blue rail")
    s+=wire([(790,178),(790,618)],BLK,"GND bridge",784,470, wid="gnd-bridge",tip="bridge: top blue rail ↔ bottom blue rail — all grounds common")
    # --- relay module (cols 1-3, top half)
    s+=mod_box(82,190,146,160,"5V RELAY MODULE","1-channel · low-trigger",
               top_pins=[(cx(0),"VCC"),(cx(1),"GND")],bot_pins=[(cx(2),"IN1")],stub_dn=360)
    s+=wire([(90,190),(90,150)],RED, wid="relay-vcc",tip="relay VCC → red rail (5 V coil supply)")
    s+=wire([(116,190),(116,178)],BLK, wid="relay-gnd",tip="relay GND → blue rail")
    s+=wire([(142,360),(142,404),(872,404),(872,210),(974,210)],GRN,"relay IN1 · pin 11",900,206, wid="relay-in1",tip="relay IN1 → Pi pin 11 (wPi 5) · active-low: write 0 = ON")
    # --- buzzer + transistor (cols 20-24, bottom half)
    s+=res_h(cx(20),CB,480,"1kΩ", wid="buzz-1k",tip="1 kΩ into the S8050 transistor base")
    s+=wire([(610,480),(580,480),(580,536),(876,536),(876,250),(974,250)],CYN,"buzzer drive · pin 15",900,246, wid="buzz-drive",tip="Pi pin 15 (wPi 8) → 1 kΩ → S8050 base")
    s+=transistor_stage(CB,CE,CC)
    s+=buzzer(701,430,BM1,BM2)
    s+=buzzer_wires()
    s+=xiao_note_p7()
    s+=legend([(RED,"5V rail"),(ORG,"3.3V rail"),(BLK,"GND"),(GRN,"relay IN1 (pin 11)"),(CYN,"buzzer drive (pin 15)")])
    s+='</svg>'
    return s

# ================= PROJECT 4 =================
def svg_p4():
    pills={9:(BLK,"GND")}
    s=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" class="wiring" data-diagram="p4" {FF}>'
    s+=f'<rect width="{W}" height="{H}" fill="#ffffff"/>'
    s+=title("PROJECT #4 · SYMPTOM-TRIAGE KIOSK — breadboard wiring",
             "Orange Pi 4 Pro · MAX30102 pulse/SpO₂ on I2C0 (pins 3/5) · red/yellow/green LEDs · buzzer · LM35 on XIAO ESP32-S3 Sense")
    s+=warning()
    s+=board("+3.3V",ORG,"+3.3V",ORG)
    s+=header(pills)
    # --- feeds + bridges
    s+=wire([(981,103),(906,103),(906,132),(800,132),(800,150)],ORG,"3.3V feed · pin 1",890,99, wid="feed-1",tip="Pi pin 1 (3.3 V) → top orange rail")
    s+=wire([(981,190),(966,190),(966,203),(830,203),(830,178)],BLK,"GND · pin 9",892,245,anchor="start",fs=9, wid="feed-gnd6",tip="Pi pin 9 (GND) → top blue rail — pin 6 is taken by your case fan")
    s+=wire([(1007,237),(1022,237),(1022,500),(872,500),(872,618),(806,618)],BLK,"GND feed · pin 14",934,496,wid="feed-14",tip="Pi pin 14 (GND) → bottom blue rail")
    s+=wire([(790,178),(790,618)],BLK,"GND bridge",784,470,wid="gnd-bridge",tip="bridge: top blue rail ↔ bottom blue rail — all grounds common")
    s+=wire([(70,156),(70,640)],ORG,"3.3V bridge (left edge)",120,636,anchor="start",fs=9, wid="bridge-left",tip="3.3 V bridge: top orange rail ↔ bottom orange rail (feeds the buzzer stage)")
    # --- MAX30102 (cols 1-5, top half)
    s+=mod_box(100,190,136,160,"MAX30102","pulse rate + SpO₂",
               top_pins=[(cx(1),"VIN"),(cx(2),"GND")],
               bot_pins=[(cx(3),"SCL"),(cx(4),"SDA"),(cx(5),"INT")],stub_dn=360)
    s+=wire([(116,190),(116,150)],ORG, wid="max-vcc",tip="MAX30102 VIN → orange rail (3.3 V — never 5 V)")
    s+=wire([(142,190),(142,178)],BLK, wid="max-gnd",tip="MAX30102 GND → blue rail")
    s+=wire([(194,360),(194,368),(812,368),(812,130),(974,130)],TEAL,"SDA → pin 3",700,126, wid="sda",tip="MAX30102 SDA → Pi pin 3 (I2C0-SDA)")
    s+=wire([(168,360),(168,380),(780,380),(780,150),(974,150)],TEAL,"SCL → pin 5",700,146, wid="scl",tip="MAX30102 SCL → Pi pin 5 (I2C0-SCL)")
    # --- LED groups
    s+=wire([(272,300),(834,300),(834,210),(974,210)],GRN,"red LED · pin 11",900,206, wid="red-led",tip="Pi pin 11 (wPi 5) → red LED via 220 Ω")
    s+=dotline([(272,306),(272,354)])
    s+=res_v(cx(7),360,420,"220Ω",dx=-10, wid="red-220",tip="220 Ω limits the red LED current")
    s+=led_sym(cx(7),cx(8),450,RED,"RED", wid="red-led",tip="red LED — long leg (anode) toward the resistor")
    s+=wire([(cx(8),452),(cx(8),618)],BLK, wid="red-cath",tip="red LED cathode (short leg) → blue rail")
    s+=wire([(376,330),(852,330),(852,230),(974,230)],YEL,"yellow LED · pin 13",700,226, wid="yellow-led",tip="Pi pin 13 (wPi 7) → yellow LED via 220 Ω")
    s+=dotline([(376,336),(376,354)])
    s+=res_v(cx(11),360,420,"220Ω",dx=-10, wid="yellow-220",tip="220 Ω limits the yellow LED current")
    s+=led_sym(cx(11),cx(12),450,"#eab308","YELLOW", wid="yellow-led",tip="yellow LED — long leg (anode) toward the resistor")
    s+=wire([(cx(12),452),(cx(12),618)],BLK, wid="yellow-cath",tip="yellow LED cathode (short leg) → blue rail")
    s+=wire([(480,270),(480,267),(1016,267),(1016,250),(1014,250)],GRN,"green LED · pin 16",700,263, wid="green-led",tip="Pi pin 16 (wPi 9) → green LED via 220 Ω")
    s+=dotline([(480,276),(480,354)])
    s+=res_v(cx(15),360,420,"220Ω",dx=-10, wid="green-220",tip="220 Ω limits the green LED current")
    s+=led_sym(cx(15),cx(16),450,"#22c55e","GREEN", wid="green-led",tip="green LED — long leg (anode) toward the resistor")
    s+=wire([(cx(16),452),(cx(16),618)],BLK, wid="green-cath",tip="green LED cathode (short leg) → blue rail")
    # --- buzzer + transistor (cols 20-24) — 3.3V via left-edge bridge
    s+=res_h(cx(20),CB,480,"1kΩ", wid="buzz-1k",tip="1 kΩ into the S8050 transistor base")
    s+=wire([(610,480),(580,480),(580,536),(876,536),(876,283),(1016,283),(1016,270),(1014,270)],CYN,"buzzer drive · pin 18",700,280, wid="buzz-drive",tip="Pi pin 18 (wPi 10) → 1 kΩ → S8050 base")
    s+=transistor_stage(CB,CE,CC)
    s+=buzzer(701,430,BM1,BM2)
    s+=buzzer_wires()
    # --- XIAO + LM35 inset (LM35 legs: +Vs / Vout / GND; XIAO pins: 5V / GND / A0)
    s+=f'<rect x="884" y="556" width="256" height="160" rx="8" fill="#f0fdf4" stroke="#86efac"/>'
    s+=f'<text x="898" y="576" font-size="11" font-weight="800" fill="#166534" {FF}>XIAO ESP32-S3 SENSE + LM35</text>'
    s+=f'<text x="898" y="592" font-size="9" font-weight="800" fill="{DARK}" {FF}>LM35 TO-92 (flat face \u2192 you)</text>'
    s+=f'<rect x="890" y="600" width="60" height="100" rx="6" fill="#14532d"/>'
    s+=f'<text x="920" y="655" font-size="9" font-weight="800" fill="#bbf7d0" text-anchor="middle" {FF}>XIAO</text>'
    for yy,lbl,col in ((615,"5V",ORG),(642,"GND",BLK),(669,"A0",YEL)):
        s+=f'<line x1="950" y1="{yy}" x2="976" y2="{yy}" stroke="{col}" stroke-width="2.4"/>'
        s+=f'<text x="946" y="{yy+3}" font-size="8" font-weight="800" fill="#bbf7d0" text-anchor="end" {FF}>{lbl}</text>'
    s+=f'<circle cx="1058" cy="650" r="16" fill="#111827"/>'
    for yy,lbl in ((636,"+Vs"),(650,"Vout"),(664,"GND")):
        s+=f'<text x="1058" y="{yy+3}" font-size="7" fill="#ffffff" text-anchor="middle" {FF}>{lbl}</text>'
    s+=wire([(976,615),(1000,615),(1000,636),(1042,636)],ORG)
    s+=wire([(976,642),(1008,642),(1008,664),(1042,664)],BLK)
    s+=wire([(976,669),(1016,669),(1016,650),(1042,650)],YEL)
    s+=f'<text x="898" y="712" font-size="9.5" fill="#166534" {FF}>USB-C \u2192 a Pi USB port (data + shared GND). LM35 needs 5 V.</text>' 
    s+=legend([(ORG,"3.3V rail"),(BLK,"GND"),(TEAL,"I2C0 SDA/SCL"),(GRN,"LED drive (red/green)"),
               (YEL,"yellow LED drive / LM35"),(CYN,"buzzer drive (pin 18)")])
    s+='</svg>'
    return s

# ================= anatomy =================
def svg_anatomy():
    w,h=700,436
    s=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" {FF}>'
    s+=f'<rect width="{w}" height="{h}" fill="#ffffff"/>'
    s+=f'<rect x="30" y="60" width="640" height="256" rx="10" fill="{BOARD}" stroke="{EDGE}" stroke-width="2"/>'
    s+=f'<line x1="46" y1="92" x2="654" y2="92" stroke="{RED}" stroke-width="4" opacity="0.45"/>'
    s+=f'<line x1="340" y1="92" x2="368" y2="92" stroke="#ffffff" stroke-width="6"/>'
    s+=f'<line x1="46" y1="112" x2="654" y2="112" stroke="#2563eb" stroke-width="4" opacity="0.45"/>'
    cols=[90+40*i for i in range(13)]
    rowsT=[136+16*i for i in range(5)]; rowsB=[234+16*i for i in range(5)]
    s+=f'<rect x="30" y="222" width="640" height="12" fill="{CHAN}"/>'
    for c in cols:
        for r in rowsT+rowsB: s+=hole(c,r)
        s+=hole(c,92)+hole(c,112)
    hx=cols[3]
    s+=f'<rect x="{hx-9}" y="126" width="18" height="82" rx="4" fill="#22c55e" opacity="0.25"/>'
    s+=f'<rect x="{hx-9}" y="224" width="18" height="82" rx="4" fill="#22c55e" opacity="0.25"/>'
    s+=f'<text x="{hx}" y="120" font-size="10" font-weight="800" fill="#15803d" text-anchor="middle" {FF}>A–E: one node</text>'
    s+=f'<text x="{hx}" y="326" font-size="10" font-weight="800" fill="#15803d" text-anchor="middle" {FF}>F–J: one node</text>'
    s+=f'<line x1="{hx+14}" y1="167" x2="{hx+14}" y2="231" stroke="#15803d" stroke-width="1.5" stroke-dasharray="3 3"/>'
    s+=f'<text x="{hx+22}" y="216" font-size="10" fill="#15803d" {FF}>gap = NOT connected</text>'
    s+=f'<text x="354" y="84" font-size="10" font-weight="800" fill="{RED}" {FF}>+ rail — may be split mid-board: beep it!</text>'
    s+=f'<text x="46" y="128" font-size="10" fill="{MUT}" {FF}>rows A B C D E</text>'
    s+=f'<text x="46" y="252" font-size="10" fill="{MUT}" {FF}>rows F G H I J</text>'
    for i,txt in enumerate([
        "1) Each vertical group of 5 holes (A–E or F–J) is one electrical node — components in the same column are connected.",
        "2) The centre channel breaks the column in two: A–E and F–J are separate nodes. Put a resistor across the gap to bridge them.",
        "3) Adjacent columns are NEVER connected — every module pin goes in its own column.",
        "4) Power rails run the length of the board (often in 5-hole groups). Top −, bottom − and mid-board splits must be bridged with jumpers."]):
        s+=f'<text x="30" y="{356+i*18}" font-size="11" fill="{DARK}" {FF}>{txt}</text>'
    s+='</svg>'
    return s

# ================= PROJECT 7B (extras: RGB mood light, status LED, fan) =================
def svg_p7b():
    pills={1:(ORG,"3V3"),2:(RED,"5V"),9:(BLK,"GND"),14:(BLK,"GND")}
    s=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" class="wiring" data-diagram="p7b" {FF}>'
    s+=f'<rect width="{W}" height="{H}" fill="#ffffff"/>'
    s+=title("PROJECT #7B · SMART HOME SENSES + EXTRAS — radar · DHT11 · RGB · status LED · fan · room-tv OLED",
             "The radar answers “is anyone in the room?” on UART7 · DHT11 = temp/humidity · the OLED (0x3C) is the room tv · build after 7A works · all signal pins 3.3 V-safe")
    s+=warning()
    s+=board("+5V",RED,"+3.3V",ORG)
    s+=header(pills)
    # --- RAIL AUDIT callout (compact — only 3 feeds + bridge remain)
    s+=f'<rect x="60" y="100" width="285" height="60" rx="8" fill="#fff7ed" stroke="#fb923c"/>'
    s+=f'<text x="72" y="115" font-size="10" font-weight="800" fill="#9a3412" {FF}>RAIL AUDIT — Pi OFF, meter beep:</text>'
    s+=f'<text x="72" y="130" font-size="9.5" fill="#9a3412" {FF}>1) pin 2 → red   2) pin 20 → top blue</text>'
    s+=f'<text x="72" y="144" font-size="9.5" fill="#9a3412" {FF}>3) pin 14 → bottom blue   4) bridge</text>'
    s+=f'<text x="72" y="158" font-size="9.5" font-weight="700" fill="#9a3412" {FF}>SILENT feed = re-seat it</text>'
    # --- feeds: pin 2 red · pin 20 top-blue · pin 14 bottom-blue · pin 1 = DHT VCC direct
    # --- feeds (pin 1 feeds the bottom orange rail: DHT11 VCC)
    s+=wire([(1007,117),(1007,120),(906,120),(906,132),(800,132),(800,150)],RED,"1) 5V feed · pin 2",890,116, wid="feed-5v",tip="Pi pin 2 (5 V) → top red rail (fan + radar VCC)")
    s+=wire([(1007,290),(1052,290),(1052,178),(1104,178)],BLK,"2) top-blue feed · pin 20",1000,268,anchor="end",fs=9, wid="feed-gnd6",tip="Pi pin 20 (GND) → top blue rail (radar + fan grounds) — MOVED off pin 9 so the OLED GND jumper has pin 9 alone (one plug per pin)")
    s+=wire([(1007,237),(1038,237),(1038,524),(856,524),(856,618),(806,618)],BLK,"3) GND feed · pin 14",940,520, wid="feed-14",tip="Pi pin 14 (GND) → bottom blue rail")
    # half-bridges: many 830 boards split each rail in the MIDDLE — one loose/moved feed
    # then powers only half a rail (bench 18:17: fan hot, radar dark on the same red rail)
    s+=wire([(360,142),(360,132),(400,132),(400,142)],RED,"half-bridge",330,124,anchor="end",fs=8.5, wid="rail-half-red",tip="RED rail: LEFT half ↔ RIGHT half — 830 boards often split each rail mid-way; without this bridge a feed on one half leaves the other half dead (the radar sits on the far half)")
    s+=wire([(360,168),(360,158),(400,158),(400,168)],BLK, wid="rail-half-blue",tip="BLUE rail: LEFT half ↔ RIGHT half — same split gotcha; bridge makes the whole strip one net")
    s+=wire([(70,178),(70,618)],BLK,"4) GND bridge",76,480,anchor="start", wid="gnd-bridge",tip="bridge: top blue rail ↔ bottom blue rail (left edge) — all grounds common")
    # --- HLK-LD2410 radar (cols 1-8, top half) — VCC/GND top, OUT/RX/TX bottom
    s+=f'<text x="194" y="250" font-size="8" font-weight="800" fill="#166534" text-anchor="middle" {FF}>✔ FIXED: VCC moved beside the fan</text>'
    s+=f'<text x="194" y="262" font-size="7.5" fill="#166534" text-anchor="middle" {FF}>(dead rail half bypassed)</text>'
    s+=mod_box(116,190,156,160,"HLK-LD2410 RADAR","front face → room",
               top_pins=[(142,"VCC"),(168,"GND")],
               bot_pins=[(194,"OUT"),(220,"RX"),(246,"TX")],stub_dn=356)
    s+=wire([(142,190),(142,150)],RED, wid="radar-vcc",tip="LD2410 VCC → red rail (5 V) — KEEP it beside the fan: the rail half it first sat on was dead (bench-fixed 2026-11-30 by moving the module)")
    s+=wire([(168,190),(168,178)],BLK, wid="radar-gnd",tip="LD2410 GND → blue rail")
    s+=wire([(246,356),(246,372),(1022,372),(1022,190),(1014,190)],PUR,"radar TX · pin 10",252,368,anchor="start", wid="radar-tx",tip="LD2410 TX → Pi pin 10 (UART7 RX) — radar speaks, Pi listens")
    s+=wire([(220,356),(220,400),(1016,400),(1016,170),(1014,170)],MAG,"pin 8 → radar RX",226,394,anchor="start", wid="radar-rx",tip="Pi pin 8 (UART7 TX) → LD2410 RX — Pi speaks, radar listens")
    # --- DHT11 (cols 10-12): legs into row E, pull-up + jumper share the A-E strip
    s+=f'<rect x="337" y="430" width="104" height="72" rx="8" fill="#ffffff" stroke="#475569" stroke-width="1.6"/>'
    for x_,t in ((350,"VCC"),(376,"DATA"),(402,"GND")):
        s+=f'<line x1="{x_}" y1="430" x2="{x_}" y2="360" stroke="#475569" stroke-width="2"/>'
        s+=f'<text x="{x_}" y="445" font-size="8.5" font-weight="700" fill="#334155" text-anchor="middle" {FF}>{t}</text>'
    s+=f'<text x="389" y="464" font-size="13" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>DHT11</text>'
    s+=f'<text x="389" y="480" font-size="10" fill="{MUT}" text-anchor="middle" {FF}>temp + humidity</text>'
    s+=wire([(350,360),(350,110),(974,110)],ORG,"DHT VCC · direct pin 1",560,104,anchor="start", wid="dht-vcc",tip="DHT11 VCC → Pi pin 1 DIRECT (M-M jumper: one male end on pin 1, other male end into the VCC column) — the orange rail is RETIRED; the 10 kΩ pull-up still works: the DATA column ties to the VCC column on the board")
    s+=wire([(376,360),(376,170),(974,170)],YEL,"DHT11 data · pin 7",700,166, wid="dht-data",tip="DHT11 DATA → Pi pin 7 (wPi 2) · leg, pull-up and jumper share one column (rows A–E)")
    s+=res_h(350,376,300,"10kΩ pull-up",ly=290, wid="dht-pullup",tip="10 kΩ pull-up: DATA column ↔ VCC column (rows A–E are one strip)")
    s+=wire([(402,360),(402,410),(446,410),(446,618)],BLK, wid="dht-gnd",tip="DHT11 GND → blue rail")
    # --- RGB LED (cols 20-25, top half): drive → row C, 220Ω E↔F, legs row G
    s+=wire([(610,300),(610,224),(1044,224),(1044,210),(1014,210)],"#e11d48","RGB red · pin 12",760,220, wid="rgb-red",tip="RGB red leg → 220 Ω → Pi pin 12 (wPi 6)")
    s+=wire([(662,300),(662,244),(950,244),(950,230),(974,230)],"#15803d","RGB green · pin 13",760,240, wid="rgb-green",tip="RGB green leg → 220 Ω → Pi pin 13 (wPi 7)")
    s+=wire([(714,300),(714,353),(1030,353),(1030,270),(1014,270)],"#1d4ed8","RGB blue · pin 18",940,349, wid="rgb-blue",tip="RGB blue leg → 220 Ω → Pi pin 18 (wPi 10)")
    s+=res_v(610,360,420,"220Ω",dx=-10, wid="rgb-red",tip="220 Ω limits the red channel current")
    s+=res_v(662,360,420,"220Ω",dx=-10, wid="rgb-green",tip="220 Ω limits the green channel current")
    s+=res_v(714,360,420,"220Ω",dx=-10, wid="rgb-blue",tip="220 Ω limits the blue channel current")
    s+=led_sym(610,636,450,"#ef4444","RED", wid="rgb-red",tip="RGB red leg — long leg (anode) toward the resistor")
    s+=led_sym(662,688,450,"#22c55e","GRN", wid="rgb-green",tip="RGB green leg — long leg (anode) toward the resistor")
    s+=led_sym(714,740,450,"#3b82f6","BLU", wid="rgb-blue",tip="RGB blue leg — long leg (anode) toward the resistor")
    s+=wire([(636,452),(636,618)],BLK, wid="rgb-com",tip="RGB longest leg (COM — common cathode) → GND rail (all three cathodes)")
    s+=wire([(688,452),(688,618)],BLK, wid="rgb-com",tip="RGB longest leg (COM — common cathode) → GND rail (all three cathodes)")
    s+=wire([(740,452),(740,618)],BLK, wid="rgb-com",tip="RGB longest leg (COM — common cathode) → GND rail (all three cathodes)")
    s+=f'<text x="745" y="527" font-size="9.5" fill="{MUT}" text-anchor="end" {FF} {HALO}>RGB LED — common cathode: three cathodes → GND · longest leg = COM</text>'
    s+=f'<text x="100" y="672" font-size="9" font-weight="700" fill="#b45309" text-anchor="start" {FF} {HALO}>status LED: RETIRED — the RGB covers status (cols 5/6/7 free)</text>'
    s+=f'<text x="100" y="688" font-size="9" fill="#334155" text-anchor="start" {FF} {HALO}>agent status colors: blue listen · yellow think · warm speak · green done · red error</text>'
    # --- status LED: RETIRED (bench 2026-11-30) — RGB covers status in software;
    #     the chain kept getting knocked loose during rework, so it is off the board.
    s+=f'<text x="100" y="540" font-size="9" font-weight="700" fill="#9ca3af" text-anchor="start" {FF} {HALO}>status LED — RETIRED · the RGB covers status · cols 5/6/7 are free</text>'
    # --- fan module (L9110 H-bridge onboard; pins IN- IN+ V G) — cols 13-18, top half
    s+=mod_box(410,186,190,84,"FAN MODULE","L9110 · pins: IN− IN+ V G",
               top_pins=((430,"IN−"),(462,"IN+"),(530,"V"),(560,"G")))
    s+=wire([(430,186),(430,178)],BLK, wid="fan-inm",tip="IN− → blue rail (GND) — held LOW; IN+ alone controls spin · move it to a second GPIO later to reverse direction")
    s+=wire([(530,186),(530,150)],RED, wid="fan-v",tip="V → red rail (5 V) — motor power, switched by the onboard L9110 driver")
    s+=wire([(560,186),(560,178)],BLK, wid="fan-g",tip="G → blue rail (GND)")
    s+=wire([(462,174),(462,163),(958,163),(958,390),(974,390)],CYN,"fan drive · pin 29 (IN+)",950,300,anchor="end", wid="fan-drive",tip="Pi pin 29 (wPi 19) → IN+ — HIGH spins, LOW stops · 3.3 V-safe, direct to the GPIO (the L9110 does the driving)")
    # notes
    # --- room tv OLED (cols 26-29, bottom half): legs into row E, wires up the A-E strips
    s+=f'<rect x="754" y="430" width="102" height="72" rx="8" fill="#ffffff" stroke="#475569" stroke-width="1.6"/>'
    # pin order = the Freenove module's SILKSCREEN order GND·VCC·SDA·SCL (bench discovery
    # 2026-12-03: the old drawing showed VCC·SDA·SCL·GND — mirrored vs the real module!)
    for x_,t in ((766,"GND"),(792,"VCC"),(818,"SDA"),(844,"SCL")):
        s+=f'<text x="{x_}" y="445" font-size="8.5" font-weight="700" fill="#334155" text-anchor="middle" {FF}>{t}</text>'
    s+=f'<text x="805" y="464" font-size="12" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>0.96 inch OLED</text>'
    s+=f'<text x="805" y="480" font-size="9.5" fill="{MUT}" text-anchor="middle" {FF}>room tv · addr 0x3C</text>'
    s+=f'<text x="805" y="494" font-size="9" font-weight="800" fill="#166534" text-anchor="middle" {FF}>✔ 3c PROVEN · 4 F-F jumpers</text>'
    # bench verdict: rails are fragile (one knocked feed kills the rail) → the OLED hangs
    # DIRECTLY on 4 female-female jumpers — no rail anywhere in its power path
    s+=wire([(766,430),(766,232),(926,232),(926,190),(974,190)],BLK,"GND · direct pin 9",700,228,anchor="start", wid="tv-gnd",tip="OLED GND (silkscreen leftmost) → Pi pin 9 DIRECT (F-F jumper, never via a rail) · match NAMES on the module, never left-to-right positions")
    s+=wire([(792,430),(792,326),(920,326),(920,270),(974,270)],ORG,"VCC · direct pin 17",700,322,anchor="start", wid="tv-vcc",tip="OLED VCC (2nd silkscreen name) → Pi pin 17 — the header's SECOND 3.3 V pin (same 3.3 V as pin 1) · one plug per pin: never stack two on pin 1, pin 1 already feeds the rails")
    s+=wire([(818,430),(818,190),(930,190),(930,130),(974,130)],"#c026d3","room tv SDA · pin 3",820,196,anchor="start", wid="tv-sda",tip="OLED SDA (3rd from left) → Pi pin 3 (I2C0-SDA) · shares the bus with the kiosk MAX30102 (0x57)")
    s+=wire([(844,430),(844,215),(944,215),(944,150),(974,150)],"#c026d3","room tv SCL · pin 5",846,211,anchor="start", wid="tv-scl",tip="OLED SCL (rightmost) → Pi pin 5 (I2C0-SCL)")
    s+=f'<rect x="884" y="556" width="256" height="150" rx="8" fill="#f0fdf4" stroke="#86efac"/>'
    s+=f'<text x="898" y="576" font-size="11" font-weight="800" fill="#166534" {FF}>Kit notes</text>'
    s+=f'<text x="898" y="594" font-size="9.5" fill="#166534" {FF}>• LD2410: label side faces the room.</text>'
    s+=f'<text x="898" y="610" font-size="9.5" fill="#166534" {FF}>• Radar FIX: VCC beside the fan — dead rail half.</text>'
    s+=f'<text x="898" y="626" font-size="9.5" fill="#166534" {FF}>• DHT VCC = pin 1 DIRECT — orange rail retired.</text>'
    s+=f'<text x="898" y="642" font-size="9.5" fill="#166534" {FF}>• Common-anode RGB? COM → 3.3 V, invert 1/0.</text>'
    s+=f'<text x="898" y="658" font-size="9.5" fill="#166534" {FF}>• Fan module (L9110): V→5 V · IN+ HIGH = spin.</text>'
    s+=f'<text x="898" y="674" font-size="9.5" fill="#166534" {FF}>• OLED room tv: direct jumpers pins 17/9/3/5.</text>'
    s+=f'<text x="898" y="690" font-size="9.5" fill="#166534" {FF}>• Status LED RETIRED (RGB covers it).</text>'
    s+=legend([(RED,"5V rail"),(ORG,"3.3V rail"),(BLK,"GND"),(PUR,"radar UART (pins 8/10)"),
               (YEL,"DHT11 data (pin 7)"),("#e11d48","RGB drives (pins 12/13/18)"),
               (CYN,"fan IN+ drive (pin 29)"),("#c026d3","room tv direct F-F (pins 17/9/3/5)")])
    s+='</svg>'
    return s

# ================= FIXES CARD (bench day) =================
def svg_fixes():
    W2, H2 = 1160, 560
    MAGC = "#c026d3"
    s = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W2} {H2}" class="wiring" data-diagram="fixes">'
    s += f'<rect width="{W2}" height="{H2}" fill="#ffffff"/>'
    s += f'<text x="{W2/2}" y="26" font-size="15" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>THE FIXES — OLED verdict test (direct jumpers) + status via the RGB (software)</text>'
    s += f'<text x="{W2/2}" y="44" font-size="10" fill="{MUT}" text-anchor="middle" {FF}>bench-proven shortcuts · 4 female-female jumpers for the OLED · zero new wires for the status indicator</text>'

    # ---- FIX 1: OLED direct to header ----
    s += f'<text x="40" y="70" font-size="12.5" font-weight="800" fill="{DARK}" {FF}>FIX 1 · OLED → 4 jumpers straight to the header (breadboard bypassed)</text>'
    pins = [(17, "3V3", 130, ORG), (3, "SDA", 190, "#0d9488"), (5, "SCL", 250, "#0d9488"), (20, "GND", 310, BLK)]
    for n, nm, y, col in pins:
        s += f'<circle cx="90" cy="{y}" r="16" fill="{col}" stroke="#94a3b8" stroke-width="1.5"/>'
        s += f'<text x="90" y="{y-24}" font-size="10" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>pin {n}</text>'
        s += f'<text x="90" y="{y+4}" font-size="8.5" font-weight="800" fill="#ffffff" text-anchor="middle" {FF}>{nm}</text>'
    # module
    s += '<rect x="400" y="100" width="180" height="240" rx="8" fill="#ffffff" stroke="#475569" stroke-width="1.6"/>'
    modpins = [("GND", 140), ("VCC", 200), ("SDA", 260), ("SCL", 320)]
    for nm, y in modpins:
        s += f'<line x1="388" y1="{y}" x2="400" y2="{y}" stroke="#475569" stroke-width="2"/>'
        s += f'<text x="406" y="{y+3.5}" font-size="9" font-weight="800" fill="#334155" {FF}>{nm}</text>'
    s += f'<text x="490" y="185" font-size="12.5" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>0.96 in OLED</text>'
    s += f'<text x="490" y="203" font-size="9.5" fill="{MUT}" text-anchor="middle" {FF}>SSD1306 · I2C 0x3C</text>'
    s += f'<text x="490" y="221" font-size="9.5" fill="{MUT}" text-anchor="middle" {FF}>room tv</text>'
    s += f'<text x="490" y="255" font-size="8.5" fill="{MUT}" text-anchor="middle" {FF}>match the NAME printed on the module,</text>'
    s += f'<text x="490" y="268" font-size="8.5" fill="{MUT}" text-anchor="middle" {FF}>never the left/right position —</text>'
    s += f'<text x="490" y="281" font-size="8.5" fill="{MUT}" text-anchor="middle" {FF}>silent scan? try the mirrored order once</text>'
    # jumpers
    s += f'<polyline points="90,130 170,130 170,200 400,200" fill="none" stroke="{ORG}" stroke-width="3" stroke-linejoin="round"/>'
    s += f'<text x="178" y="196" font-size="9" font-weight="700" fill="{ORG}" {FF}>3.3 V · pin 17 → VCC (pin 1 also 3.3 V — never stack two plugs)</text>'
    s += f'<polyline points="90,190 240,190 240,260 400,260" fill="none" stroke="{MAGC}" stroke-width="3" stroke-linejoin="round"/>'
    s += f'<text x="248" y="188" font-size="9" font-weight="700" fill="{MAGC}" {FF}>SDA · pin 3 → SDA</text>'
    s += f'<polyline points="90,250 310,250 310,320 400,320" fill="none" stroke="{MAGC}" stroke-width="3" stroke-linejoin="round"/>'
    s += f'<text x="318" y="316" font-size="9" font-weight="700" fill="{MAGC}" {FF}>SCL · pin 5 → SCL</text>'
    s += f'<polyline points="90,310 110,310 110,88 380,88 380,140 400,140" fill="none" stroke="{BLK}" stroke-width="3" stroke-linejoin="round"/>'
    s += f'<text x="120" y="82" font-size="9" font-weight="700" fill="{BLK}" {FF}>GND · pin 20 → GND</text>'
    s += f'<rect x="40" y="360" width="540" height="64" rx="8" fill="#f0fdf4" stroke="#86efac"/>'
    s += f'<text x="56" y="380" font-size="10" font-weight="700" fill="#166534" {FF}>Verdict: sudo i2cdetect -y 0 → "3c" = ALIVE — direct jumpers ARE the final wiring (never back to the rails).</text>'
    s += f'<text x="56" y="396" font-size="10" fill="#166534" {FF}>Empty on BOTH orders = module dead → use the kit LCD 128x32 (also 0x3C),</text>'
    s += f'<text x="56" y="412" font-size="10" fill="#166534" {FF}>or the terminal room tv in demo_agent.py — the demo does not wait.</text>'

    # ---- FIX 2: status via RGB ----
    s += f'<text x="620" y="70" font-size="12.5" font-weight="800" fill="{DARK}" {FF}>FIX 2 · status indicator = the RGB you already have (software)</text>'
    for x_, col, nm, pin, wpi in ((700, "#ef4444", "RED", "pin 12", "wPi 6"), (790, "#22c55e", "GREEN", "pin 13", "wPi 7"), (880, "#3b82f6", "BLUE", "pin 18", "wPi 10")):
        s += f'<line x1="{x_}" y1="120" x2="{x_}" y2="165" stroke="#92400e" stroke-width="2"/>'
        s += f'<rect x="{x_-7}" y="135" width="14" height="22" rx="3" fill="#fde68a" stroke="#b45309"/>'
        s += f'<circle cx="{x_}" cy="190" r="12" fill="{col}" stroke="#111827"/>'
        s += f'<text x="{x_}" y="112" font-size="8.5" font-weight="700" fill="{DARK}" text-anchor="middle" {FF}>{pin}</text>'
        s += f'<text x="{x_}" y="100" font-size="8.5" fill="{MUT}" text-anchor="middle" {FF}>({wpi})</text>'
        s += f'<text x="{x_}" y="215" font-size="8.5" font-weight="700" fill="{col}" text-anchor="middle" {FF}>{nm}</text>'
    s += '<line x1="700" y1="202" x2="880" y2="202" stroke="#111827" stroke-width="2"/>'
    s += '<line x1="790" y1="202" x2="790" y2="240" stroke="#111827" stroke-width="2"/>'
    s += f'<text x="790" y="256" font-size="8.5" font-weight="700" fill="{DARK}" text-anchor="middle" {FF}>longest leg (COM) → GND rail · 220 Ω each color · common cathode</text>'
    s += f'<rect x="620" y="280" width="500" height="118" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>'
    roles = [("blue pulse", "listening"), ("yellow", "thinking"), ("warm white", "speaking"),
             ("green", "command done"), ("red flash", "error"), ("soft green", "someone present (radar)")]
    for i, (colr, role) in enumerate(roles):
        y = 302 + (i // 2) * 26
        x = 644 + (i % 2) * 250
        s += f'<circle cx="{x}" cy="{y-4}" r="6" fill="#cbd5e1" stroke="#94a3b8"/>'
        s += f'<text x="{x+12}" y="{y}" font-size="10" fill="#334155" {FF}><tspan font-weight="800">{colr}</tspan> = {role}</text>'
    s += f'<text x="636" y="382" font-size="9.5" fill="{MUT}" {FF}>demo_agent.py pulses these automatically — no new wires, no new parts, works today.</text>'

    # ---- optional single-LED spare map ----
    s += f'<text x="620" y="420" font-size="11" font-weight="800" fill="{DARK}" {FF}>optional single-LED spare (debug later):</text>'
    rows = [("G", 440, "#0284c7"), ("H", 462, "#92400e"), ("I", 484, "#ef4444"), ("J", 506, "#111827")]
    for t, y, c in rows:
        s += f'<text x="880" y="{y+3.5}" font-size="8.5" font-weight="700" fill="{MUT}" text-anchor="end" {FF}>{t}</text>'
        for x_ in (900, 926, 952):
            s += f'<circle cx="{x_}" cy="{y}" r="5" fill="#eef0f3" stroke="#cbd5e1"/>'
    for x_, y, c in ((900, 440, "#0284c7"), (900, 462, "#92400e"), (926, 462, "#92400e"), (926, 484, "#ef4444"), (952, 484, "#ef4444"), (952, 506, "#111827")):
        s += f'<circle cx="{x_}" cy="{y}" r="4" fill="{c}" stroke="#ffffff" stroke-width="1"/>'
    s += f''
    s += f'<text x="620" y="510" font-size="8.5" fill="{MUT}" {FF}>col 5 jumper G · 220Ω legs H · LED legs I · GND jumper J — same COLUMN = connected · drive: pin 40 or pin 16</text>'

    s += f'<text x="{W2/2}" y="546" font-size="9.5" fill="{MUT}" text-anchor="middle" {FF}>and the morning list: 7A = relay IN1 → pin 11 (0 = ON) · buzzer + → 3.3 V rail, − → 1kΩ → S8050 → pin 15 · rails from pins 2 / 9 / 1 / 14</text>'
    s += '</svg>'
    return s

open("breadboard_anatomy.svg","w").write(svg_anatomy())
open("project7_breadboard.svg","w").write(svg_p7())
open("project7b_extras.svg","w").write(svg_p7b())
# ================= DHT11 VERDICT CARD =================
def svg_dht_fix():
    W2, H2 = 1160, 620
    s = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W2} {H2}" class="wiring" data-diagram="dhtfix">'
    s += f'<rect width="{W2}" height="{H2}" fill="#ffffff"/>'
    s += f'<text x="{W2/2}" y="26" font-size="15" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>DHT11 VERDICT — leg map + the LED power test that ends the software-vs-hardware question</text>'
    s += f'<text x="{W2/2}" y="44" font-size="10" fill="{MUT}" text-anchor="middle" {FF}>the probe already PROVED the software path (drove LOW, read 0; released, read 1) — what remains is physical: GND path, leg placement, the sensor itself</text>'

    # ---- LEFT: hole map (rows A-E, three columns) ----
    s += f'<text x="40" y="70" font-size="12.5" font-weight="800" fill="{DARK}" {FF}>1. THE LEG MAP — one leg per column</text>'
    s += '<rect x="90" y="90" width="250" height="130" rx="6" fill="#f8fafc" stroke="#cbd5e1"/>'
    cols = ((130, "VCC", ORG), (210, "DATA", "#b45309"), (290, "GND", BLK))
    for x, nm, c in cols:
        s += f'<line x1="{x}" y1="100" x2="{x}" y2="210" stroke="{c}" stroke-width="2" opacity="0.35"/>'
        s += f'<text x="{x}" y="238" font-size="9" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>{nm}</text>'
    for y in (104, 124, 144, 164, 184):
        for x in (130, 210, 290):
            s += f'<circle cx="{x}" cy="{y}" r="4.5" fill="#eef0f3" stroke="#cbd5e1"/>'
    for t, y in (("A", 104), ("B", 124), ("C", 144), ("D", 164), ("E", 184)):
        s += f'<text x="76" y="{y+3.5}" font-size="8.5" font-weight="700" fill="{MUT}" text-anchor="end" {FF}>{t}</text>'
    # jumpers (row A) + pull-up (row C) + sensor legs (row E)
    s += f'<line x1="60" y1="104" x2="130" y2="104" stroke="{ORG}" stroke-width="3"/>'
    s += f'<text x="58" y="92" font-size="9" font-weight="700" fill="{ORG}" {FF}>pin 1 DIRECT</text>'
    s += f'<line x1="210" y1="104" x2="360" y2="104" stroke="{YEL}" stroke-width="3"/>'
    s += f'<text x="252" y="96" font-size="9" font-weight="700" fill="{DARK}" {FF}>pin 7</text>'
    s += f'<line x1="290" y1="104" x2="290" y2="86" stroke="{BLK}" stroke-width="3"/>'
    s += f'<line x1="290" y1="86" x2="345" y2="86" stroke="{BLK}" stroke-width="3"/>'
    s += f'<text x="300" y="80" font-size="8.5" font-weight="700" fill="{BLK}" {FF}>blue rail</text>'
    s += res_h(130, 210, 144, "10kΩ pull-up", ly=134, wid="dht-pullup", tip="10 k pull-up sits in the SAME two columns as the sensor legs — rows A-E are one strip")
    for x in (130, 210, 290):
        s += f'<line x1="{x}" y1="{x==210 and 262 or 262}" x2="{x}" y2="184" stroke="#475569" stroke-width="2.5"/>'
    s += '<rect x="108" y="262" width="206" height="44" rx="8" fill="#ffffff" stroke="#475569" stroke-width="1.6"/>'
    s += f'<text x="211" y="281" font-size="12" font-weight="800" fill="{DARK}" text-anchor="middle" {FF}>DHT11</text>'
    s += f'<text x="211" y="297" font-size="9" fill="{MUT}" text-anchor="middle" {FF}>+ · DATA · -   (flat side toward you)</text>'
    s += f'<text x="60" y="322" font-size="9" fill="{MUT}" {FF}>one leg per column · rows A-E are ONE node per column · off by one column = total silence</text>'

    # ---- MIDDLE: LED power test ----
    s += f'<text x="470" y="70" font-size="12.5" font-weight="800" fill="{DARK}" {FF}>2. THE LED TEST — proves the power path (Pi ON)</text>'
    s += f'<circle cx="560" cy="200" r="7" fill="{ORG}" stroke="#94a3b8"/><text x="560" y="224" font-size="9" font-weight="700" fill="{DARK}" text-anchor="middle" {FF}>VCC column</text><text x="560" y="236" font-size="8.5" fill="{MUT}" text-anchor="middle" {FF}>(a free hole in it)</text>'
    s += f'<circle cx="920" cy="200" r="7" fill="{BLK}" stroke="#94a3b8"/><text x="920" y="224" font-size="9" font-weight="700" fill="{DARK}" text-anchor="middle" {FF}>GND column</text><text x="920" y="236" font-size="8.5" fill="{MUT}" text-anchor="middle" {FF}>(a free hole in it)</text>'
    s += '<polyline points="560,200 560,150 640,150" fill="none" stroke="{ORG}" stroke-width="3" stroke-linejoin="round"/>'.replace("{ORG}", ORG)
    s += res_h(640, 720, 150, "220Ω", ly=140, wid="dht-ledtest", tip="LED test: VCC column -> 220 ohm -> LED long leg -> short leg -> GND column. Lights = the whole power path is good.")
    s += '<line x1="720" y1="150" x2="770" y2="150" stroke="#92400e" stroke-width="3"/>'
    s += led_sym(770, 800, 150, "#ef4444", "LED", wid="dht-ledtest", tip="long leg toward the resistor (VCC side), short leg toward GND column")
    s += '<polyline points="800,150 920,150 920,200" fill="none" stroke="{BLK}" stroke-width="3" stroke-linejoin="round"/>'.replace("{BLK}", BLK)
    s += f'<text x="620" y="268" font-size="9.5" fill="{MUT}" {FF}>use a RED LED · the LED borrows free holes in the sensor\'s VCC and GND columns —</text>'
    s += f'<text x="620" y="282" font-size="9.5" fill="{MUT}" {FF}>if it lights, those columns reach pin 1 and the blue rail with power to spare.</text>'

    # ---- RIGHT: verdict tree ----
    s += f'<text x="700" y="330" font-size="12.5" font-weight="800" fill="{DARK}" {FF}>3. THE VERDICT — three outcomes, no ambiguity</text>'
    s += '<rect x="700" y="342" width="420" height="64" rx="8" fill="#f0fdf4" stroke="#86efac"/>'
    s += f'<text x="714" y="362" font-size="10" font-weight="800" fill="#166534" {FF}>LED LIGHTS + run gives a reading → DONE. Screenshot it.</text>'
    s += f'<text x="714" y="378" font-size="9.5" fill="#166534" {FF}>LED LIGHTS + still SILENT after re-plugging legs ×2 runs →</text>'
    s += f'<text x="714" y="392" font-size="9.5" fill="#166534" {FF}>sensor dead — swap DS18B20 into the SAME three columns.</text>'
    s += '<rect x="700" y="414" width="420" height="56" rx="8" fill="#fff7ed" stroke="#fb923c"/>'
    s += f'<text x="714" y="434" font-size="10" font-weight="800" fill="#9a3412" {FF}>LED DARK → the GND path is broken:</text>'
    s += f'<text x="714" y="450" font-size="9.5" fill="#9a3412" {FF}>pull + re-seat the GND jumper at BOTH ends, LED again, then run.</text>'
    s += '<rect x="700" y="478" width="420" height="56" rx="8" fill="#fef2f2" stroke="#fca5a5"/>'
    s += f'<text x="714" y="498" font-size="10" font-weight="800" fill="#b91c1c" {FF}>DS18B20 swap (same columns, same 10k, pin 7 kept):</text>'
    s += f'<text x="714" y="514" font-size="9.5" fill="#b91c1c" {FF}>ls /boot/dtb/*/overlay/*w1* → append w1-gpio + param_w1_gpiopin=356</text>'
    s += f'<text x="714" y="528" font-size="9.5" fill="#b91c1c" {FF}>to /boot/orangepiEnv.txt → reboot → sudo python3 ds18b20_read.py</text>'

    s += f'<text x="{W2/2}" y="560" font-size="10" font-weight="800" fill="{TEAL}" text-anchor="middle" {FF}>ALREADY PROVEN — do not re-debug: sysfs → pin 7 → DATA column → pull-up → VCC column → pin 1 (probe: LOW reads 0, released reads 1)</text>'
    s += f'<text x="{W2/2}" y="580" font-size="9.5" fill="{MUT}" text-anchor="middle" {FF}>bench logs = evidence chain: bb 1 pull-up · probe pin-path · capture logs · LED test · verdict — include them all in the write-up</text>'
    s += '</svg>'
    return s

open("project7_fixes.svg","w").write(svg_fixes())
open("project7_dht_fix.svg","w").write(svg_dht_fix())
open("project4_breadboard.svg","w").write(svg_p4())
print("done")
