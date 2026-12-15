#!/usr/bin/env python3
"""
PERSONALITY - how Momo talks.
-----------------------------
Every reply Momo speaks goes through line(key, ...). Each situation has a bank of
phrasings in one consistent character: warm, a little witty, attentive, brief
enough to sound natural out loud. Momo:

  * never repeats the same phrasing twice in a row (recent lines are skipped)
  * knows the time of day ("It's late - easy on the eyes")
  * notices the room ("The fan's already on")
  * says hello again after you've been away a while
  * occasionally adds a small aside, but never more than one per reply

Offline and instant - no language model needed, so replies stay fast.
Call yourself something else:  MOMO_CALL_ME="boss"  (default "sir").
"""
import os
import random
import time
from collections import defaultdict, deque

NAME = os.environ.get("MOMO_CALL_ME", "sir").strip() or "sir"

_recent = defaultdict(lambda: deque(maxlen=4))   # key -> recently used phrasings
_last_seen = {}                                  # session -> time of last message

BANK = {
    # ---------------------------------------------------------------- devices
    "light_on": ["There you go, {name} - light's on.", "Let there be light.",
                 "Lights on. Much better.", "Done. The room light is on.",
                 "Light's on, {name}.", "Brightening things up for you."],
    "light_on_late": ["Light's on. It's late, so go easy on the eyes, {name}.",
                      "There's your light. Burning the midnight oil?"],
    "light_off": ["Lights off.", "Done - the room's dark now.", "Light's off, {name}.",
                  "Off it goes.", "Lights out."],
    "fan_on": ["Fan's on - cool breeze incoming.", "Switching on the fan. You'll feel it in a moment.",
               "Fan's spinning, {name}.", "Done, fan on.", "Here comes some fresh air."],
    "fan_off": ["Fan's off.", "Fan off. Nice and quiet now.", "Done - the fan's taking a break.",
                "Fan switched off, {name}."],
    "chime_on": ["Ding! Chime's on.", "Chime's ringing.", "Bell's on, {name}."],
    "chime_off": ["Chime silenced.", "Quiet again.", "The bell's off."],
    "already_on": ["The {dev} is already on, {name}.", "Already on - I'm one step ahead of you.",
                   "Good news: the {dev} was already on.", "The {dev}'s on already, {name}."],
    "already_off": ["The {dev} is already off, {name}.", "It's already off.",
                    "Nothing to do - the {dev} was off already."],
    "all_on": ["Everything's on. Full power, {name}.", "All devices on - the room's awake.",
               "Done - I've switched everything on."],
    "all_off": ["Everything's off. Peace and quiet.", "All off, {name}. The room's resting.",
                "Done - I've switched everything off."],
    "mood": ["Mood light's {color} now. Nice choice.", "{Color} it is.", "Painting the room {color}.",
             "There - a soft {color} glow.", "{Color} mood light, coming right up."],
    "mood_off": ["Mood light's off.", "Colours off, {name}.", "Done - the mood light is off."],

    # ---------------------------------------------------------------- senses
    "presence_yes": ["Yes, someone's here - about {d} centimetres from the sensor.",
                     "I can see someone, roughly {d} centimetres away.",
                     "You're not alone - someone's about {d} centimetres out."],
    "presence_yes_nodist": ["Yes, someone's in the room.", "I can see someone here."],
    "presence_no": ["Nobody here but me.", "The room's empty.", "All clear - no one around.",
                    "Just me and the furniture, {name}."],
    "presence_down": ["My radar isn't answering right now. Ask me again in a moment.",
                      "I can't reach the radar at the moment - give it a second."],
    "temp": ["It's {t} degrees{hum}. {comment}", "Right now it's {t} degrees{hum}. {comment}",
             "The room's at {t} degrees{hum}. {comment}"],
    "temp_cold": ["A bit chilly.", "On the cool side.", "Grab a sweater, maybe."],
    "temp_ok": ["Pretty comfortable.", "Just about perfect.", "Nice and pleasant."],
    "temp_warm": ["Getting warm.", "A little warm in here.", "Warming up."],
    "temp_hot": ["That's hot!", "Properly warm in here.", "Toasty, {name}."],
    "sensor_down": ["My temperature sensor is having a moment. Try again shortly.",
                    "I couldn't get a reading just now - ask me again in a bit."],

    # ---------------------------------------------------------------- routines
    "goodnight": ["Goodnight, {name}. Lights off, fan on, a soft blue night light{rain}.",
                  "Sleep mode on. Lights off, fan on, blue night light{rain}. Sweet dreams, {name}.",
                  "Time to rest, {name}. I've switched the lights off, the fan on and the night light blue{rain}."],
    "rain_suffix": [", and some rain to help you drift off", ", and the sound of rain playing",
                    ", with rain sounds in the background"],
    "morning": ["Good morning, {name}! Lights are on and the rain's off. Shall I read today's calendar?",
                "Rise and shine, {name}. I've put the lights on. Want to hear what's on today?",
                "Morning! Hope you slept well. Lights on, night mode off. Shall I go through today's calendar?"],
    "rain_on": ["Rain sounds on. Very relaxing.", "Here comes the rain - the cosy kind.",
                "Rain's playing, {name}. Enjoy."],
    "rain_off": ["Rain stopped.", "The rain's cleared up.", "Rain off - back to the quiet."],

    # ---------------------------------------------------------------- conversation
    "greet": ["Good {part}, {name}. What can I do for you?", "Hey {name}! What's the plan?",
              "Hello, {name}. I'm all ears.", "Hi there, {name}. How can I help?",
              "Good {part}! Momo at your service."],
    "welcome_back": ["Welcome back.", "Good to hear from you again.", "Hey, you're back.",
                     "There you are."],
    "color_unknown": ["I can't make {color} with this LED, {name}. I've got {colors}. Which one?",
                      "{Color} is beyond my little LED, sorry. Pick one of {colors}?"],
    "thanks": ["Anytime, {name}.", "Happy to help.", "That's what I'm here for.", "You got it.",
               "My pleasure, {name}."],
    "ack": ["Alright, {name}.", "Okay. I'm here if you need anything.", "Got it.", "Sure thing."],
    "how_are_you": ["Feeling sharp today, thanks for asking. What can I do for you?",
                    "Never better - I've had nothing but electricity all day.",
                    "All systems running smoothly, {name}. And you?",
                    "Doing great, thank you. The room's in good shape too."],
    "bye": ["Goodbye, {name}. I'll keep an eye on things.", "See you later, {name}.",
            "Take care - I'll be right here."],
    "confirm_no": ["Okay, {name}. I'll leave it.", "No problem.", "Alright, I won't.",
                   "Fair enough.", "Understood."],
    "stray_answer": ["I haven't asked you anything yet, {name}. What would you like?",
                     "Hmm, there's nothing waiting for an answer. What can I do for you?"],
    "unknown": ["Hmm, I didn't quite get that. Could you say it another way?",
                "Sorry {name}, that one went over my head. Say 'help' for ideas.",
                "I'm not sure what you mean - maybe rephrase it?",
                "That's a new one for me. Try different words?",
                "I didn't catch that, {name}. One more time?"],
    "cal_add_prefix": ["Got it. ", "Noted. ", "Sure thing. ", "Done. ", ""],
    "help": ["I look after your room: the light, the fan, the chime and the mood light. "
             "I can tell you the temperature, whether anyone's here, play music or rain, "
             "and keep your calendar with reminders. Just talk to me normally, {name}.",
             "Think of me as your room's caretaker. Lights, fan, mood colours, music, rain "
             "sounds, temperature, who's in the room, and your calendar - ask away, {name}."],

    # ---------------------------------------------------------------- small asides
    "aside_late": ["It's getting late, by the way.", "Don't stay up too long, {name}."],
    "aside_morning": ["Hope your morning's going well.", ""],
}


def part_of_day(hour=None):
    hour = time.localtime().tm_hour if hour is None else hour
    return ("morning" if 5 <= hour < 12 else "afternoon" if hour < 18
            else "evening" if hour < 23 else "night")


def is_late(hour=None):
    hour = time.localtime().tm_hour if hour is None else hour
    return hour >= 23 or hour < 5


def line(key, **slots):
    """A phrasing for `key` that wasn't used in the last few replies, filled in."""
    options = BANK[key]
    fresh = [o for o in options if o not in _recent[key]] or options
    choice = random.choice(fresh)
    _recent[key].append(choice)
    slots.setdefault("name", NAME)
    slots.setdefault("part", part_of_day())
    if "color" in slots:
        slots.setdefault("Color", str(slots["color"]).capitalize())
    text = choice.format(**slots)
    return text[0].upper() + text[1:] if text else text


def maybe(key, chance=0.2, **slots):
    """An optional aside, said only now and then (so it stays charming, not repetitive)."""
    return (" " + line(key, **slots)) if random.random() < chance else ""


def device_name(slot):
    return {"room light": "light", "room fan": "fan", "room chime": "chime",
            "mood light": "mood light"}.get(slot, slot)


def switched(slot, on):
    key = {"room light": "light", "room fan": "fan", "room chime": "chime"}.get(slot)
    if not key:
        return line("all_on" if on else "all_off")
    if key == "light" and on and is_late():
        return line("light_on_late")
    return line(f"{key}_{'on' if on else 'off'}")


def temperature(t, hum=None):
    comment = line("temp_cold" if t <= 18 else "temp_ok" if t <= 24
                   else "temp_warm" if t <= 27 else "temp_hot")
    hum_txt = f" with {hum:g} percent humidity" if hum else ""
    return line("temp", t=f"{t:g}", hum=hum_txt, comment=comment)


def greeting_prefix(session, gap_hours=2):
    """'Welcome back, sir.' when someone returns after a while (once per return)."""
    now = time.time()
    last = _last_seen.get(session)
    _last_seen[session] = now
    if last is not None and now - last > gap_hours * 3600:
        return line("welcome_back") + " "
    return ""
