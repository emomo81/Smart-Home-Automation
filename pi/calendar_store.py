#!/usr/bin/env python3
"""
CALENDAR — natural-speech calendar for Momo (add / query / cancel / move / remind).
---------------------------------------------------------------------------------
The NLU model decides the INTENT (calendar_add / calendar_query / calendar_delete /
calendar_move); this module does the ENTITY extraction for those intents:

    "remind me to call mum tomorrow at 6 pm"
        -> {"title": "call mum", "date": 2026-12-10, "time": 18:00}

Pure standard library (no dateutil) so it runs on the Pi as-is. Events live in
calendar.json next to this file; export_ics() writes a .ics file that Google
Calendar / Outlook / Apple Calendar import directly.

CLI (handy for testing on the Pi):
    python3 calendar_store.py parse "dentist appointment friday at 3pm"
    python3 calendar_store.py list
    python3 calendar_store.py ics            # -> calendar.ics
"""
import json, os, re, sys, threading, uuid
from datetime import date, datetime, time as dtime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
CAL = os.environ.get("MOMO_CALENDAR", os.path.join(HERE, "calendar.json"))
_LOCK = threading.Lock()

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"])}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9
NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
            "fifteen": 15, "twenty": 20, "thirty": 30, "forty five": 45, "forty-five": 45,
            "a couple of": 2, "a few": 3, "an": 1, "a": 1, "half an": 0.5}
PART_OF_DAY = {"morning": dtime(9), "afternoon": dtime(15), "evening": dtime(19),
               "tonight": dtime(20), "night": dtime(20), "noon": dtime(12),
               "midday": dtime(12), "lunch": dtime(12), "lunchtime": dtime(12),
               "midnight": dtime(0)}

_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|" \
       r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_ORD = r"(\d{1,2})(?:st|nd|rd|th)?"
_NUM = r"(\d+|" + "|".join(sorted(map(re.escape, NUMWORDS), key=len, reverse=True)) + r")"


def now():
    """Overridable clock (tests set calendar_store.now = lambda: ...)."""
    return datetime.now()


# --------------------------------------------------------------- normalising
def _norm(text):
    t = " " + text.lower().strip() + " "
    t = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", t)            # whisper writes "3 p.m."
    t = re.sub(r"(\d)\s*o'?\s?clock", r"\1", t)
    t = re.sub(r"[?!,;]", " ", t)
    return re.sub(r"\s+", " ", t)


def _num(s):
    s = s.strip()
    return float(s) if s.replace(".", "").isdigit() else NUMWORDS.get(s, 1)


# --------------------------------------------------------------- date / time
def parse_when(text, base=None, default_date=True):
    """Find date + time phrases. Returns (date|None, time|None, spans) where spans
    are (start, end) character ranges in the normalised text (to strip from the title)."""
    base = base or now()
    t = _norm(text)
    spans, d, tm = [], None, None

    def take(m):
        spans.append(m.span())

    # relative offsets: "in 2 hours", "in 30 minutes", "in 3 days", "in a week"
    m = re.search(r"\bin " + _NUM + r" ?(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b", t)
    if m:
        n, unit = _num(m.group(1)), m.group(2)
        if unit.startswith(("sec", "min", "hour", "hr")):
            step = {"s": timedelta(seconds=1), "m": timedelta(minutes=1)}.get(unit[0], timedelta(hours=1))
            dt = base + step * n
            take(m)
            return dt.date(), dt.time().replace(microsecond=0), spans
        d = (base + timedelta(days=n * (7 if unit.startswith("week") else 1))).date()
        take(m)

    if d is None:
        for pat, fn in (
            (r"\b(?:on )?(?:the )?day after tomorrow\b", lambda m: base.date() + timedelta(2)),
            (r"\b(?:for |on )?(?:today|this day)\b", lambda m: base.date()),
            (r"\b(?:for |on )?tomorrow\b", lambda m: base.date() + timedelta(1)),
            (r"\b(?:for |on )?tonight\b", lambda m: base.date()),
            (r"\b(?:on |for )?(?:this )?weekend\b", lambda m: _next_weekday(base.date(), 5, True)),
            (r"\b(?:for |on )?next week\b", lambda m: base.date() + timedelta(7 - base.weekday())),
            # "next friday", "this friday", "on friday", "friday"
            (r"\b(?:on |for )?(next|this|coming)? ?(" + "|".join(WEEKDAYS) + r")\b",
             lambda m: _next_weekday(base.date(), WEEKDAYS.index(m.group(2)),
                                     m.group(1) != "next")),
            # "december 12th", "dec 12", "on the 12th of december", "12 december"
            (r"\b(?:on )?(?:the )?" + _ORD + r" (?:of )?(" + _MON + r")\b",
             lambda m: _month_day(base.date(), MONTHS[m.group(2)[:3]], int(m.group(1)))),
            (r"\b(?:on )?(" + _MON + r") (?:the )?" + _ORD + r"\b",
             lambda m: _month_day(base.date(), MONTHS[m.group(1)[:3]], int(m.group(2)))),
            (r"\b(?:on )?(\d{4})-(\d{2})-(\d{2})\b",
             lambda m: date(int(m.group(1)), int(m.group(2)), int(m.group(3)))),
            # "on the 12th"
            (r"\b(?:on )?the " + _ORD + r"\b(?! (?:minute|hour))",
             lambda m: _month_day(base.date(), base.month, int(m.group(1)), roll_month=True)),
        ):
            m = re.search(pat, t)
            if m:
                try:
                    d = fn(m)
                except ValueError:
                    continue
                take(m)
                break

    # time: "at 3", "at 3:30 pm", "15:00", "3pm", "at noon", "in the morning"
    m = (re.search(r"\b(?:at |by |from )?(\d{1,2}):(\d{2}) ?(am|pm)?\b", t)
         or re.search(r"\b(?:at |by |from )?(\d{1,2}) ?()(am|pm)\b", t)
         or re.search(r"\b(?:at |by )(\d{1,2})()()\b(?! (?:minutes?|hours?|days?|people|of))", t)
         or re.search(r"\bat (one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)()"
                      r"(?: (am|pm))?\b", t))
    if m:
        h = int(m.group(1)) if m.group(1).isdigit() else NUMWORDS[m.group(1)]
        mi = int(m.group(2)) if m.group(2) else 0
        ap = m.group(3)
        if not ap:                                         # no am/pm said
            after = t[m.end():]
            if re.match(r" (?:in the )?(?:afternoon|evening|tonight|at night)", after) or \
                    "tonight" in t or "evening" in t or "afternoon" in t:
                ap = "pm"
            elif re.match(r" (?:in the )?morning", after) or "morning" in t:
                ap = "am"
            elif 1 <= h <= 7:
                ap = "pm"                                  # "at 3" means 3 pm for meetings
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        if 0 <= h < 24 and 0 <= mi < 60:
            tm = dtime(h, mi)
            take(m)
    for word, at in PART_OF_DAY.items():
        m = re.search(r"\b(?:in the |at |this |for )?" + word + r"\b", t)
        if m:
            if tm is None:
                tm = at
            take(m)
            if word in ("tonight",) and d is None:
                d = base.date()

    if d is None and tm is not None and default_date:      # time only: today, or tomorrow if passed
        d = base.date() if datetime.combine(base.date(), tm) > base else base.date() + timedelta(1)
    return d, tm, spans


def _next_weekday(today, wd, allow_today):
    delta = (wd - today.weekday()) % 7
    if delta == 0 and not allow_today:
        delta = 7
    return today + timedelta(delta)


def _month_day(today, month, day, roll_month=False):
    d = date(today.year, month, day)
    if d < today:
        if roll_month:
            m2 = month % 12 + 1
            d = date(today.year + (month == 12), m2, day)
        else:
            d = date(today.year + 1, month, day)
    return d


# --------------------------------------------------------------- title
ADD_TRIGGERS = (r"\b(?:can you |could you |please |hey momo |momo )*"
                r"(?:add|schedule|book|put|create|set up|make|plan|remind me(?: to| about| of)?|"
                r"don'?t let me forget(?: to)?|note(?: down)?|i have|i've got|i got)\b")
FILLER = (r"\b(?:to|on|in|into|onto) (?:my|the) (?:calendar|schedule|agenda|diary)\b|"
          r"\b(?:a |an )?(?:new )?(?:event|entry|reminder)(?: for| called| to)?\b|"
          r"\b(?:to my|on my|in my)\b|\bplease\b|\bfor me\b|\bcalendar\b")


def extract_title(text, spans=None):
    t = _norm(text)
    if spans:
        for s, e in sorted(spans, reverse=True):
            t = t[:s] + " " + t[e:]
    t = re.sub(ADD_TRIGGERS, " ", t, count=1)
    t = re.sub(FILLER, " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .-")
    t = re.sub(r"^(?:a|an|the|my|that|about|to|for)\s+", "", t)
    t = re.sub(r"\s+(?:at|on|for|by|from|in|the)$", "", t)
    return t.strip() or "event"


def parse_event(text):
    d, tm, spans = parse_when(text)
    return {"title": extract_title(text, spans), "date": d, "time": tm}


_VERBS = (r"\b(?:cancel|delete|remove|drop|erase|clear|move|reschedule|push|postpone|shift|"
          r"change|bring forward|what(?:'s| is)?|do i have|read|show|check|any|am i|"
          r"on|in|from|my|the|calendar|schedule|agenda|please)\b")


def entities(intent, text):
    """Intent-aware entity extraction -> JSON-safe dict for the NLU response."""
    def iso(d, tm):
        return {"date": d.isoformat() if d else None, "time": tm.strftime("%H:%M") if tm else None}
    if intent == "calendar_add":
        ev = parse_event(text)
        return {"title": ev["title"], **iso(ev["date"], ev["time"])}
    if intent == "calendar_query":
        s, e, label = _range_for(text)
        return {"range": label, "from": s.isoformat(timespec="minutes") if s else None,
                "to": e.isoformat(timespec="minutes") if e and e != datetime.max else None}
    t = _norm(text)
    if intent == "calendar_move":
        m = re.search(r"\b(?:to|until|till|for)\b(?!.*\b(?:to|until|till)\b)", t)
        what, target = (t[:m.start()], t[m.end():]) if m else (t, "")
        d, tm, _ = parse_when(target, default_date=False)
        return {"event": re.sub(r"\s+", " ", re.sub(_VERBS, " ", what)).strip() or None,
                "new": iso(d, tm)}
    d, tm, spans = parse_when(text, default_date=False)    # calendar_delete
    for a, b in sorted(spans, reverse=True):
        t = t[:a] + " " + t[b:]
    return {"event": re.sub(r"\s+", " ", re.sub(_VERBS, " ", t)).strip() or None, **iso(d, tm)}


# --------------------------------------------------------------- store
def load():
    try:
        with open(CAL) as fh:
            cal = json.load(fh)
    except (OSError, ValueError):
        return []
    out = []
    for e in cal:                                         # migrate old {"text","added"} rows
        if "title" not in e:
            e = {"id": uuid.uuid4().hex[:8], "title": e.get("text", "event"), "start": None,
                 "all_day": True, "added": e.get("added", ""), "reminded": True}
        out.append(e)
    return out


def save(cal):
    tmp = CAL + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(cal, fh, indent=1)
    os.replace(tmp, CAL)


def _start(e):
    return datetime.fromisoformat(e["start"]) if e.get("start") else None


def _sorted(cal):
    return sorted(cal, key=lambda e: (_start(e) is None, _start(e) or datetime.max))


def speak_when(e, base=None):
    s = _start(e)
    if not s:
        return ""
    base = (base or now()).date()
    days = (s.date() - base).days
    if days == 0:
        day = "today"
    elif days == 1:
        day = "tomorrow"
    elif days == -1:
        day = "yesterday"
    elif 1 < days < 7:
        day = WEEKDAYS[s.weekday()].capitalize()
    else:
        day = f"{WEEKDAYS[s.weekday()].capitalize()} {s.strftime('%B')} {s.day}"
    if e.get("all_day"):
        return day
    hm = s.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    if hm == "12 PM":
        hm = "noon"
    return f"{day} at {hm}"


# --------------------------------------------------------------- actions
def add(text):
    ev = parse_event(text)
    d, tm = ev["date"], ev["time"]
    all_day = tm is None
    start = datetime.combine(d, tm or dtime(9)) if d else None
    e = {"id": uuid.uuid4().hex[:8], "title": ev["title"],
         "start": start.isoformat(timespec="seconds") if start else None,
         "all_day": all_day, "added": now().strftime("%Y-%m-%d %H:%M"),
         "reminded": start is None or start <= now()}
    with _LOCK:
        cal = load()
        cal.append(e)
        save(cal)
    when = speak_when(e)
    if when:
        return f"Added {e['title']} to your calendar, {when}."
    return f"Added {e['title']} to your calendar. When is it, sir?"


def _range_for(text):
    """Which window does a query ask about? -> (start, end, label)"""
    base = now()
    t = _norm(text)
    today = datetime.combine(base.date(), dtime())
    if re.search(r"\b(?:this|the) week\b|\bweek\b", t) and "next week" not in t:
        return base, today + timedelta(7 - base.weekday()), "this week"
    if "next week" in t:
        s = today + timedelta(7 - base.weekday())
        return s, s + timedelta(7), "next week"
    if re.search(r"\b(?:next|upcoming|coming up)\b", t):
        return base, datetime.max, "next"
    d, _, _ = parse_when(text)
    if d:
        s = datetime.combine(d, dtime())
        return s, s + timedelta(1), speak_when({"start": s.isoformat(), "all_day": True})
    return None, None, "all"


def query(text=""):
    cal = _sorted(load())
    s, e, label = _range_for(text)
    if label == "next":
        upcoming = [x for x in cal if _start(x) and _start(x) >= now()]
        if not upcoming:
            return "Nothing coming up on your calendar."
        x = upcoming[0]
        return f"Next up: {x['title']}, {speak_when(x)}."
    if s is not None:
        hits = [x for x in cal if _start(x) and s <= _start(x) < e]
    else:                                                  # "what's on my calendar" -> upcoming + undated
        hits = [x for x in cal if not _start(x) or _start(x) >= now() - timedelta(hours=1)]
    if not hits:
        return "Your calendar is empty." if label == "all" and not cal else \
               f"Nothing on your calendar {'' if label == 'all' else label}.".replace("  ", " ").replace(" .", ".")
    parts = [x["title"] + (f", {speak_when(x)}" if _start(x) else "") for x in hits[:8]]
    head = f"You have {len(hits)} {'thing' if len(hits) == 1 else 'things'}" + \
           ("" if label == "all" else f" {label}")
    more = f" and {len(hits) - 8} more" if len(hits) > 8 else ""
    return head + ": " + "; ".join(parts) + more + "."


def _find(text, cal):
    """Best event for 'cancel the dentist' -> word-overlap on titles, date narrows it."""
    t = _norm(text)
    d, tm, spans = parse_when(text)
    for s, e in sorted(spans, reverse=True):
        t = t[:s] + " " + t[e:]
    t = re.sub(r"\b(?:cancel|delete|remove|drop|clear|erase|move|reschedule|push|shift|change|"
               r"postpone|bring forward|my|the|a|an|to|from|on|calendar|"
               r"please|for|it|that|this|one)\b", " ", t)
    words = set(w for w in re.findall(r"[a-z0-9']+", t) if len(w) > 1)
    best, score = None, 0
    for e in cal:
        title_words = set(re.findall(r"[a-z0-9']+", e["title"].lower()))
        sc = len(words & title_words) * 2
        st = _start(e)
        if d and st and st.date() == d:
            sc += 1
        if tm and st and st.time() == tm:
            sc += 1
        if sc > score:
            best, score = e, sc
    generic = {"event", "events", "appointment", "meeting", "thing", "reminder"}
    if best is None and cal and words <= generic:   # "cancel it" / "cancel the meeting"
        upcoming = [e for e in cal if _start(e) and _start(e) >= now() - timedelta(minutes=30)]
        if d:
            upcoming = [e for e in upcoming if _start(e).date() == d] or upcoming
        best = min(upcoming, key=_start) if upcoming else max(cal, key=lambda e: e.get("added", ""))
    return best


def delete(text):
    t = _norm(text)
    with _LOCK:
        cal = load()
        if re.search(r"\b(?:clear|wipe|empty|delete everything|cancel everything|"
                     r"cancel all|delete all|remove all)\b", t):
            s, e, label = _range_for(text)
            if s is None:
                n = len(cal)
                save([])
                return f"Cleared your calendar, {n} {'event' if n == 1 else 'events'} removed."
            keep = [x for x in cal if not (_start(x) and s <= _start(x) < e)]
            n = len(cal) - len(keep)
            save(keep)
            return f"Cleared {n} {'event' if n == 1 else 'events'} {label}."
        if re.search(r"\b(?:last|latest|that) (?:one|event|entry)\b|\bundo\b", t) and cal:
            victim = max(cal, key=lambda x: x.get("added", ""))
        else:
            victim = _find(text, cal)
        if not victim:
            return "I couldn't find that on your calendar."
        cal = [x for x in cal if x["id"] != victim["id"]]
        save(cal)
    when = speak_when(victim)
    return f"Cancelled {victim['title']}" + (f", {when}" if when else "") + "."


def move(text):
    """'move the dentist to friday at 4pm' -> new date/time for the matched event."""
    t = _norm(text)
    m = re.search(r"\b(?:to|until|till|for)\b(?!.*\b(?:to|until|till)\b)", t)
    target = t[m.end():] if m else t
    what = t[:m.start()] if m else t
    nd, ntm, _ = parse_when(target, default_date=False)   # "to 2pm" keeps the old day
    with _LOCK:
        cal = load()
        e = _find(what, cal) or _find(text, cal)
        if not e:
            return "I couldn't find that event to move."
        if not nd and not ntm:
            return f"When should I move {e['title']} to?"
        old = _start(e)
        d = nd or (old.date() if old else now().date())
        tm = ntm or (old.time() if old and not e.get("all_day") else None)
        start = datetime.combine(d, tm or dtime(9))
        e["start"] = start.isoformat(timespec="seconds")
        e["all_day"] = tm is None
        e["reminded"] = start <= now()
        save(cal)
    return f"Moved {e['title']} to {speak_when(e)}."


def due_reminders(lead_minutes=10):
    """Reminder messages that are due now; marks them so each is said once.
      - heads-up `lead_minutes` before the start (only if the event was added earlier
        than that - "remind me in 30 seconds" gets no pointless heads-up)
      - "It's time" at the start itself
    Called every few seconds from the agent's background thread."""
    out = []
    t = now()
    with _LOCK:
        cal = load()
        changed = False
        for e in cal:
            st = _start(e)
            if not st or e.get("all_day") or e.get("reminded"):
                continue
            if st <= t <= st + timedelta(minutes=30):           # it's time
                e["reminded"] = e["reminded_early"] = True
                out.append(f"It's time, sir: {e['title']}.")
                changed = True
            elif not e.get("reminded_early") and st - timedelta(minutes=lead_minutes) <= t < st:
                e["reminded_early"] = True
                try:
                    added = datetime.strptime(e.get("added", ""), "%Y-%m-%d %H:%M")
                except ValueError:
                    added = t
                if st - added > timedelta(minutes=lead_minutes):   # there was time for a heads-up
                    mins = max(1, round((st - t).total_seconds() / 60))
                    out.append(f"Reminder, sir: {e['title']} in {mins} "
                               f"{'minute' if mins == 1 else 'minutes'}, {speak_when(e)}.")
                changed = True
        if changed:
            save(cal)
    return out


def export_ics(path=None):
    path = path or os.path.join(HERE, "calendar.ics")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Momo//Smart Home Assistant//EN"]
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    for e in load():
        st = _start(e)
        if not st:
            continue
        lines += ["BEGIN:VEVENT", f"UID:{e['id']}@momo", f"DTSTAMP:{stamp}",
                  f"SUMMARY:{e['title']}"]
        if e.get("all_day"):
            lines += [f"DTSTART;VALUE=DATE:{st:%Y%m%d}",
                      f"DTEND;VALUE=DATE:{st + timedelta(1):%Y%m%d}"]
        else:
            lines += [f"DTSTART:{st:%Y%m%dT%H%M%S}",
                      f"DTEND:{st + timedelta(hours=1):%Y%m%dT%H%M%S}",
                      "BEGIN:VALARM", "TRIGGER:-PT10M", "ACTION:DISPLAY",
                      f"DESCRIPTION:{e['title']}", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    with open(path, "w") as fh:
        fh.write("\r\n".join(lines) + "\r\n")
    n = sum(1 for x in lines if x == "BEGIN:VEVENT")
    return f"Exported {n} {'event' if n == 1 else 'events'} to {os.path.basename(path)}. Import it into Google Calendar."


# --------------------------------------------------------------- intent rules
# Model-first; these are the rule backup and the arbiter between calendar sub-intents.
CAL_WORD = r"(?:calendar|schedule|agenda|diary|appointments?|meetings?|events?|plans?)"
ADD_RE = re.compile(r"\b(?:remind me|don'?t let me forget|add .+ (?:to|on|in) (?:my|the) "
                    + CAL_WORD + r"|(?:schedule|book|plan|set up) (?:a|an|my|the)?\s?\w+|"
                    r"(?:add|create|put|make) (?:a|an)? ?(?:new )?(?:event|appointment|meeting|"
                    r"reminder|entry)|i have (?:a|an) \w+.*\b(?:at|on|tomorrow|today))\b", re.I)
QUERY_RE = re.compile(r"\b(?:what(?:'s| is| do i have)? (?:on |in )?(?:my |the )?" + CAL_WORD +
                      r"|what do i have|what(?:'s| is) (?:next|coming up|planned)|read (?:me )?(?:my )?"
                      + CAL_WORD + r"|(?:any|do i have (?:any)?) " + CAL_WORD +
                      r"|am i (?:free|busy)|my " + CAL_WORD + r" (?:for|today|tomorrow|this|on)|"
                      r"when is (?:my|the) )", re.I)
DELETE_RE = re.compile(r"\b(?:cancel|delete|remove|drop|erase|clear) (?:my |the |that |all |everything)?"
                       r"(?:.+)?|\bundo (?:that|the last)\b", re.I)
MOVE_RE = re.compile(r"\b(?:move|reschedule|push|postpone|shift|bring forward|change) .+\b(?:to|until|till)\b",
                     re.I)
ADD_VERB_RE = re.compile(r"^(?:please |can you |could you |hey momo |momo )*(?:add|put|create|book|"
                         r"schedule|plan|note|set up|remind)\b", re.I)
DEVICE_RE = re.compile(r"\b(?:light|lamp|fan|tv|screen|chime|bell|rgb|mood|music|song|rain|volume)\b",
                       re.I)


def rule_intent(text):
    """Best calendar intent for this text by rules, or None."""
    t = text.lower()
    if MOVE_RE.search(t) and (re.search(CAL_WORD, t) or _find(t, load())):
        return "calendar_move"
    if DELETE_RE.search(t) and not DEVICE_RE.search(t) and \
            (re.search(CAL_WORD, t) or _find(t, load()) or re.search(r"\bundo\b", t)):
        return "calendar_delete"
    if QUERY_RE.search(t):
        return "calendar_query"
    no_device = not DEVICE_RE.search(re.sub(CAL_WORD, "", t))
    if ADD_RE.search(t) and no_device:
        return "calendar_add"
    if ADD_VERB_RE.search(t) and no_device and (re.search(CAL_WORD, t) or any(parse_when(t)[:2])):
        return "calendar_add"                              # "add football practice on dec 20"
    return None


def handle(intent, text):
    return {"calendar_add": add, "calendar_query": query, "calendar_delete": delete,
            "calendar_move": move}[intent](text)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    arg = " ".join(sys.argv[2:])
    if cmd == "parse":
        ev = parse_event(arg)
        print({"title": ev["title"], "date": str(ev["date"]), "time": str(ev["time"]),
               "rule_intent": rule_intent(arg)})
    elif cmd == "ics":
        print(export_ics())
    else:
        print(query(arg))
