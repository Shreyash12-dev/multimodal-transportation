"""Build the Conversation agent's evaluation set (Doc 1 D15 step 3) and the synthetic LLM answers for CI.

    python scripts/build_language_eval.py        -> tests/fixtures/language_eval.json
                                                    tests/fixtures/llm_recorded/parse_responses.json

The queries are written from hand-written sentence patterns in English, Hindi (Devanagari), Marathi
(Devanagari), Hinglish and Marathi-English (Latin), filled with Pune landmarks in the script a speaker would
use (gazetteer names, transliterations and the user's own words "college" / "कॉलेज"), budgets and deadlines in
the forms people say them (Rs 100, ₹१००, सौ रुपये, शंभर रुपयांत, दोनशे, do sau; 9 AM, 9 बजे तक, नऊ
वाजेपर्यंत, साडे नऊच्या आत, सवा आठ, पावणे दहा, half past nine), plus a block of fully hand-written queries.
Each item has the expected origin, destination, budget and deadline (and whether a question must be asked).

parse_responses.json holds the answer a correct parser LLM would give for each query (place text as written,
"HH:MM" times, stated limits, soft wishes), marked "source": "synthetic". CI replays them, so the eval measures
everything AFTER the LLM (place resolution in three scripts, time and money conversion, the never-invent check,
clarification). Real LLM accuracy needs `scripts/record_llm_responses.py` (or LANG_EVAL_LIVE=1) with a key.
Deterministic (seeded); re-run after editing the patterns.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
EVAL_PATH = FIXTURES / "language_eval.json"
RESPONSES_PATH = FIXTURES / "llm_recorded" / "parse_responses.json"
SEED = 20261127
PER_GROUP = 64  # generated items per language group (5 groups) + the hand-written block

COLLEGE = "COEP Technological University"  # the eval user's saved college
# expected gazetteer name -> how people write it: (English / Latin, Hindi Devanagari, Marathi Devanagari)
PLACES: dict[str, tuple[str, str, str]] = {
    "Shaniwar Wada": ("Shaniwar Wada", "शनिवार वाड़ा", "शनिवार वाडा"),
    "Shreemant Dagdusheth Halwai Ganpati Temple": ("Dagdusheth Ganpati", "दगडूशेठ गणपति", "दगडूशेठ गणपती"),
    "Swargate Bus Stand": ("Swargate", "स्वारगेट", "स्वारगेट"),
    "Pune Railway Station": ("Pune Station", "पुणे स्टेशन", "पुणे स्टेशन"),
    "Shivajinagar Railway Station": ("Shivajinagar Station", "शिवाजीनगर स्टेशन", "शिवाजीनगर स्टेशन"),
    "Hinjewadi Phase 1": ("Hinjewadi Phase 1", "हिंजवडी फेज 1", "हिंजवडी फेज १"),
    "Hinjewadi Phase 3": ("Hinjewadi Phase 3", "हिंजवडी फेज 3", "हिंजवडी फेज ३"),
    "Magarpatta City": ("Magarpatta", "मगरपट्टा सिटी", "मगरपट्टा सिटी"),
    "Savitribai Phule Pune University": ("Pune University", "पुणे विश्वविद्यालय", "पुणे विद्यापीठ"),
    "Fergusson College": ("Fergusson College", "फर्ग्युसन कॉलेज", "फर्ग्युसन महाविद्यालय"),
    "Phoenix Marketcity": ("Phoenix Mall", "फीनिक्स मार्केटसिटी", "फिनिक्स मार्केटसिटी"),
    "Ruby Hall Clinic": ("Ruby Hall", "रूबी हॉल क्लिनिक", "रुबी हॉल क्लिनिक"),
    "Sassoon General Hospital": ("Sassoon Hospital", "ससून जनरल अस्पताल", "ससून"),
    "Sarasbaug": ("Sarasbaug", "सारसबाग", "सारसबाग"),
    "Aga Khan Palace": ("Aga Khan Palace", "आगा खान पैलेस", "आगाखान पॅलेस"),
    "Laxmi Road": ("Laxmi Road", "लक्ष्मी रोड", "लक्ष्मी रस्ता"),
    "Koregaon Park": ("Koregaon Park", "कोरेगांव पार्क", "कोरेगाव पार्क"),
    "Kothrud": ("Kothrud", "कोथरूड", "कोथरूड"),
    "Hadapsar": ("Hadapsar", "हडपसर", "हडपसर"),
    "Viman Nagar": ("Viman Nagar", "विमान नगर", "विमान नगर"),
    "Wakad": ("Wakad", "वाकड", "वाकड"),
    "Baner": ("Baner", "बाणेर", "बाणेर"),
    "Pune Airport": ("Pune Airport", "पुणे हवाई अड्डा", "पुणे विमानतळ"),
    "Civil Court Metro Station": ("Civil Court metro", "सिविल कोर्ट मेट्रो स्टेशन", "सिव्हिल कोर्ट"),
    "Pimpri Chinchwad": ("Pimpri", "पिंपरी चिंचवड़", "पिंपरी"),
    "Kasba Ganpati Temple": ("Kasba Ganpati", "कसबा गणपति मंदिर", "कसबा गणपती"),
    "Deccan Gymkhana": ("Deccan", "डेक्कन जिमखाना", "डेक्कन जिमखाना"),
    COLLEGE: ("college", "कॉलेज", "कॉलेज"),
}
SCRIPT = {"en": 0, "hi": 1, "mr": 2, "hinglish": 0, "mr_latin": 0}
LANG = {"en": "en", "hi": "hi", "mr": "mr", "hinglish": "hi", "mr_latin": "mr"}

DEV = str.maketrans("0123456789", "०१२३४५६७८९")
BUDGETS = [30, 40, 50, 60, 80, 100, 120, 150, 200, 250, 300, 500]
HI_NUM = {50: "पचास", 100: "सौ", 150: "डेढ़ सौ", 200: "दो सौ", 250: "ढाई सौ", 300: "तीन सौ", 500: "पाँच सौ"}
MR_NUM = {50: "पन्नास", 100: "शंभर", 150: "दीडशे", 200: "दोनशे", 250: "अडीचशे", 300: "तीनशे", 500: "पाचशे"}
HIN_LAT = {100: "sau", 150: "dedh sau", 200: "do sau", 500: "paanch sau"}
MR_LAT = {100: "shambhar", 200: "donshe", 500: "pachshe"}
HOUR_EN = {6: "six", 8: "eight", 9: "nine", 10: "ten", 11: "eleven"}
HOUR_HI = {6: "छह", 8: "आठ", 9: "नौ", 10: "दस", 11: "ग्यारह"}
HOUR_MR = {6: "सहा", 8: "आठ", 9: "नऊ", 10: "दहा", 11: "अकरा"}
HOUR_LAT = {6: "chhe", 8: "aath", 9: "nau", 10: "das", 11: "gyarah"}
DEADLINES = [(8, 0), (8, 15), (8, 30), (8, 45), (9, 0), (9, 15), (9, 30), (10, 0), (10, 30), (11, 0), (18, 0)]


# ---------------------------------------------------------------- phrase renderers
def budget_phrase(group: str, n: int, rng: random.Random) -> str:
    forms: list[str]
    if group == "en":
        forms = [f"Rs {n}", f"₹{n}", f"{n} rupees", f"Rs. {n}", f"{n} bucks"]
        if n == 100:
            forms.append("a hundred rupees")
    elif group == "hi":
        forms = [f"{n} रुपये", f"₹{n}", f"{str(n).translate(DEV)} रुपये"]
        if n in HI_NUM:
            forms += [f"{HI_NUM[n]} रुपये"] * 2
    elif group == "mr":
        forms = [f"{n} रुपयांत", f"₹{n} मध्ये", f"{str(n).translate(DEV)} रुपयांत"]
        if n in MR_NUM:
            forms += [f"{MR_NUM[n]} रुपयांत"] * 2
    elif group == "hinglish":
        forms = [f"{n} rs", f"{n} rupaye", f"Rs {n}"]
        if n in HIN_LAT:
            forms.append(f"{HIN_LAT[n]} rupaye")
    else:
        forms = [f"{n} rupayat", f"Rs {n} madhye"]
        if n in MR_LAT:
            forms.append(f"{MR_LAT[n]} rupayat")
    return rng.choice(forms)


def deadline_phrase(group: str, hm: tuple[int, int], rng: random.Random) -> str:
    h, m = hm
    h12 = h % 12 or 12
    nxt = (h + 1) % 12 or 12
    if group == "en":
        ampm = "AM" if h < 12 else "PM"
        forms = [f"by {h12}:{m:02d} {ampm}", f"before {h12}:{m:02d}"]
        if m == 0:
            forms += [f"by {h12} {ampm}", f"by {h12} {ampm.lower()}"]
        if m == 30 and h12 in HOUR_EN:
            forms.append(f"by half past {HOUR_EN[h12]}")
        if m == 15 and h12 in HOUR_EN:
            forms.append(f"by quarter past {HOUR_EN[h12]}")
        if m == 45 and nxt in HOUR_EN:
            forms.append(f"by quarter to {HOUR_EN[nxt]}")
        return rng.choice(forms)
    if group == "hi":
        day = "शाम" if h >= 12 else "सुबह"
        forms = [f"{day} {h12}:{m:02d} बजे तक", f"{str(h12).translate(DEV)}:{m:02d} तक"]
        if m == 0:
            forms += [f"{h12} बजे तक", f"{day} {HOUR_HI.get(h12, h12)} बजे तक"]
        if m == 30 and h12 in HOUR_HI:
            forms.append(f"साढ़े {HOUR_HI[h12]} बजे तक")
        if m == 15 and h12 in HOUR_HI:
            forms.append(f"सवा {HOUR_HI[h12]} बजे तक")
        if m == 45 and nxt in HOUR_HI:
            forms.append(f"पौने {HOUR_HI[nxt]} बजे तक")
        return rng.choice(forms)
    if group == "mr":
        day = "संध्याकाळी" if h >= 12 else "सकाळी"
        forms = [f"{day} {h12}:{m:02d} पर्यंत", f"{str(h12).translate(DEV)}:{m:02d} वाजेपर्यंत"]
        if m == 0:
            forms += [f"{HOUR_MR.get(h12, h12)} वाजेपर्यंत", f"{day} {h12} वाजता"]
        if m == 30 and h12 in HOUR_MR:
            forms.append(f"साडे {HOUR_MR[h12]}च्या आत")
        if m == 15 and h12 in HOUR_MR:
            forms.append(f"सव्वा {HOUR_MR[h12]}पर्यंत")
        if m == 45 and nxt in HOUR_MR:
            forms.append(f"पावणे {HOUR_MR[nxt]}च्या आधी")
        return rng.choice(forms)
    if group == "hinglish":
        forms = [f"{h12}:{m:02d} tak", f"{h12}:{m:02d} baje tak"]
        if m == 0:
            forms += [f"{h12} baje tak", f"{HOUR_LAT.get(h12, h12)} baje tak"]
        if m == 30 and h12 in HOUR_LAT:
            forms.append(f"saade {HOUR_LAT[h12]} baje tak")
        if m == 15 and h12 in HOUR_LAT:
            forms.append(f"sava {HOUR_LAT[h12]} tak")
        return rng.choice(forms)
    forms = [f"{h12}:{m:02d} paryant", f"{h12}:{m:02d} vajta"]
    if m == 0:
        forms.append(f"{h12} vajeparyant")
    if m == 30 and h12 in HOUR_LAT:
        forms.append(f"saade {HOUR_LAT[h12]} paryant")
    return rng.choice(forms)


# ---------------------------------------------------------------- sentence patterns
# {o} origin, {d} destination, {b} budget, {t} deadline. prefs: soft wishes a correct parser reports.
# `o_suffix` / `d_suffix`: case endings glued to the place in that pattern (Marathi), kept in the LLM answer.
PATTERNS: dict[str, list[dict[str, Any]]] = {
    "en": [
        {"t": "from {o} to {d} {t}"},
        {"t": "I want to reach {d} {t}, budget {b}"},
        {"t": "{o} to {d}, cheapest option please", "prefs": {"cost": "high"}},
        {"t": "Need to get to {d} from {o} {t}"},
        {"t": "How do I go to {d}? I have {b}"},
        {"t": "take me to {d}"},
        {"t": "I have {b}, need to reach {d} {t}, and don't want to walk much", "prefs": {"walk": "high"}},
        {"t": "Going from {o} to {d}, max {b}, {t}"},
        {"t": "{d} {t} please, avoid crowded buses", "prefs": {"crowd": "high"}},
        {"t": "Fastest route to {d} from {o}", "prefs": {"time": "high"}},
        {"t": "I'm at {o}. Want to go to {d} {t}."},
        {"t": "Need to be at {d} {t}, I can spend {b}"},
        {"t": "route to {d}"},
        {"t": "Can you plan {o} to {d} with {b}?"},
        {"t": "Exam at {d} {t}, leaving from {o}", "prefs": {"on_time": "high"}},
        {"t": "get me to {d} cheap, under {b}", "prefs": {"cost": "high"}},
        {"t": "near {d}, {t}", "d_near": True},
        {"t": "I want to go somewhere {t}", "no_d": True},
        {"t": "from {o}, {t}", "no_d": True},
    ],
    "hi": [
        {"t": "मुझे {o} से {d} जाना है {t}"},
        {"t": "{d} जाना है, {b} में"},
        {"t": "{o} से {d} तक का सबसे सस्ता रास्ता बताओ", "prefs": {"cost": "high"}},
        {"t": "मुझे {d} पहुँचना है {t}, बजट {b}"},
        {"t": "{d} कैसे जाऊँ? मेरे पास {b} हैं"},
        {"t": "{o} से {d}, {t}, ज़्यादा पैदल नहीं चलना", "prefs": {"walk": "high"}},
        {"t": "मुझे {d} जाना है"},
        {"t": "{d} के लिए सबसे तेज़ रास्ता, {o} से", "prefs": {"time": "high"}},
        {"t": "{t} {d} पहुँचना है, {b} तक खर्च कर सकता हूँ"},
        {"t": "भीड़ कम वाला रास्ता {o} से {d}", "prefs": {"crowd": "high"}},
        {"t": "{d} के पास जाना है {t}", "d_near": True},
        {"t": "मुझे कहीं जाना है {t}", "no_d": True},
        {"t": "{o} से निकलना है", "no_d": True},
        {"t": "{d} पहुँचना है {t}"},
    ],
    "mr": [
        {"t": "मला {o}हून {d}ला जायचे आहे {t}", "o_suffix": "हून", "d_suffix": "ला"},
        {"t": "{d}ला जायचे आहे, {b}", "d_suffix": "ला"},
        {
            "t": "{o}वरून {d}पर्यंत स्वस्त मार्ग सांगा",
            "o_suffix": "वरून",
            "d_suffix": "पर्यंत",
            "prefs": {"cost": "high"},
        },
        {"t": "मला {d}ला {t} पोहोचायचे आहे, बजेट {b}", "d_suffix": "ला"},
        {"t": "{d}ला कसे जायचे? माझ्याकडे {b} आहेत", "d_suffix": "ला"},
        {"t": "{o} ते {d}, {t}, जास्त चालायचे नाही", "prefs": {"walk": "high"}},
        {"t": "मला {d}ला जायचे आहे", "d_suffix": "ला"},
        {"t": "{d}जवळ जायचे आहे {t}", "d_near": True, "d_suffix": "जवळ"},
        {"t": "{o}हून {d}ला लवकर जायचे आहे", "o_suffix": "हून", "d_suffix": "ला", "prefs": {"time": "high"}},
        {"t": "गर्दी नको, {o} ते {d}", "prefs": {"crowd": "high"}},
        {"t": "मला कुठेतरी जायचे आहे {t}", "no_d": True},
        {"t": "{t} {d}ला पोहोचायचे आहे", "d_suffix": "ला"},
        {"t": "{d}ला जायचंय, {b}, बस नको", "d_suffix": "ला", "avoid": ["bus"]},
    ],
    "hinglish": [
        {"t": "{o} se {d} jaana hai {t}"},
        {"t": "mujhe {d} jaana hai, budget {b}"},
        {"t": "{d} kaise jaun? {b} hai mere paas"},
        {"t": "{o} se {d} sabse sasta route batao", "prefs": {"cost": "high"}},
        {"t": "{d} pahunchna hai {t}, zyada chalna nahi", "prefs": {"walk": "high"}},
        {"t": "{o} to {d} jaldi wala route {t}", "prefs": {"time": "high"}},
        {"t": "{d} ke paas drop chahiye, {b}", "d_near": True},
        {"t": "mujhe kahin jaana hai {t}", "no_d": True},
        {"t": "bhai {o} se {d} ka route, {b} max"},
    ],
    "mr_latin": [
        {"t": "mala {o} varun {d} la jayche aahe {t}"},
        {"t": "{d} la jayche aahe, {b}"},
        {"t": "{o} te {d} swasta route sanga", "prefs": {"cost": "high"}},
        {"t": "mala {d} la {t} pohochaycha aahe"},
        {"t": "{d} javal jayche aahe", "d_near": True},
        {"t": "mala kuthetari jayche aahe {t}", "no_d": True},
        {"t": "{o} pasun {d} paryant, {b}, bus nako", "avoid": ["bus"]},
    ],
}

# Fully hand-written queries: (group, text, origin, destination, budget, deadline, llm answer overrides)
HANDWRITTEN: list[tuple[str, str, str | None, str | None, float | None, str | None, dict[str, Any]]] = [
    (
        "en",
        "I have Rs 100, need to reach college by 9 AM, and don't want to walk much",
        None,
        COLLEGE,
        100,
        "09:00",
        {"destination": "college", "preferences": {"walk": "high", "on_time": "high"}},
    ),
    (
        "en",
        "Interview at Magarpatta at 10:30, starting from Wakad, can spend up to 300",
        "Wakad",
        "Magarpatta City",
        300,
        "10:30",
        {"origin": "Wakad", "destination": "Magarpatta", "preferences": {"on_time": "high"}},
    ),
    (
        "en",
        "my train leaves Pune Station at 8:45, I'm in Kothrud",
        "Kothrud",
        "Pune Railway Station",
        None,
        "08:45",
        {"origin": "Kothrud", "destination": "Pune Station", "preferences": {"on_time": "high"}},
    ),
    (
        "en",
        "safest way to Koregaon Park tonight, money is not an issue",
        None,
        "Koregaon Park",
        None,
        None,
        {"destination": "Koregaon Park", "preferences": {"safety": "high", "cost": "low"}},
    ),
    (
        "en",
        "drop me near Dagdusheth by quarter past ten",
        None,
        "Shreemant Dagdusheth Halwai Ganpati Temple",
        None,
        "10:15",
        {"destination": "near Dagdusheth"},
    ),
    ("en", "what's the weather like?", None, None, None, None, {"confidence": 0.1}),
    (
        "en",
        "Hinjewadi Ph 3 to Shivajinagar station, under Rs.80 please",
        "Hinjewadi Phase 3",
        "Shivajinagar Railway Station",
        80,
        None,
        {"origin": "Hinjewadi Ph 3", "destination": "Shivajinagar station"},
    ),
    (
        "hi",
        "मुझे सुबह नौ बजे तक पुणे विश्वविद्यालय पहुँचना है, सौ रुपये से ज़्यादा नहीं",
        None,
        "Savitribai Phule Pune University",
        100,
        "09:00",
        {"destination": "पुणे विश्वविद्यालय"},
    ),
    (
        "hi",
        "स्वारगेट से हडपसर, डेढ़ सौ रुपये में, भीड़ नहीं चाहिए",
        "Swargate Bus Stand",
        "Hadapsar",
        150,
        None,
        {"origin": "स्वारगेट", "destination": "हडपसर", "preferences": {"crowd": "high"}},
    ),
    ("hi", "कॉलेज जाना है साढ़े आठ बजे तक", None, COLLEGE, None, "08:30", {"destination": "कॉलेज"}),
    (
        "hi",
        "रात को सुरक्षित रास्ता चाहिए, पुणे स्टेशन से कोरेगांव पार्क, पैसे की चिंता नहीं",
        "Pune Railway Station",
        "Koregaon Park",
        None,
        None,
        {"origin": "पुणे स्टेशन", "destination": "कोरेगांव पार्क", "preferences": {"safety": "high", "cost": "low"}},
    ),
    (
        "hi",
        "दगडूशेठ के पास जाना है, ₹६० तक",
        None,
        "Shreemant Dagdusheth Halwai Ganpati Temple",
        60,
        None,
        {"destination": "दगडूशेठ के पास"},
    ),
    ("hi", "कितना समय लगेगा?", None, None, None, None, {"confidence": 0.2}),
    (
        "mr",
        "मला शंभर रुपयांत नऊ वाजेपर्यंत कॉलेजला पोहोचायचे आहे, जास्त चालायचे नाही",
        None,
        COLLEGE,
        100,
        "09:00",
        {"destination": "कॉलेजला", "preferences": {"walk": "high"}},
    ),
    (
        "mr",
        "स्वारगेटहून शनिवार वाड्याला जायचे आहे",
        "Swargate Bus Stand",
        "Shaniwar Wada",
        None,
        None,
        {"origin": "स्वारगेटहून", "destination": "शनिवार वाड्याला"},
    ),
    (
        "mr",
        "मला दगडूशेठजवळ जायचे आहे, दोनशे रुपयांत, बस नको",
        None,
        "Shreemant Dagdusheth Halwai Ganpati Temple",
        200,
        None,
        {"destination": "दगडूशेठजवळ", "avoid_modes": ["bus"]},
    ),
    (
        "mr",
        "पावणे दहाच्या आधी पुणे विमानतळावर पोहोचायचे आहे",
        None,
        "Pune Airport",
        None,
        "09:45",
        {"destination": "पुणे विमानतळावर", "preferences": {"on_time": "high"}},
    ),
    (
        "mr",
        "हिंजवडी फेज ३ हून बाणेरला, १२० रुपयांपर्यंत",
        "Hinjewadi Phase 3",
        "Baner",
        120,
        None,
        {"origin": "हिंजवडी फेज ३ हून", "destination": "बाणेरला"},
    ),
    ("mr", "तुम्ही कोण आहात?", None, None, None, None, {"confidence": 0.1}),
    (
        "hinglish",
        "yaar 9:30 tak Phoenix mall pahunchna hai, Viman Nagar se, 100 rs max",
        "Viman Nagar",
        "Phoenix Marketcity",
        100,
        "09:30",
        {"origin": "Viman Nagar", "destination": "Phoenix mall"},
    ),
    (
        "hinglish",
        "college jaana hai sava nau tak, sasta wala",
        None,
        COLLEGE,
        None,
        "09:15",
        {"destination": "college", "preferences": {"cost": "high"}},
    ),
    (
        "hinglish",
        "Laxmi Road se Ruby Hall, do sau rupaye tak",
        "Laxmi Road",
        "Ruby Hall Clinic",
        200,
        None,
        {"origin": "Laxmi Road", "destination": "Ruby Hall"},
    ),
    (
        "mr_latin",
        "mala college la saade nau paryant pohochaycha aahe, shambhar rupayat",
        None,
        COLLEGE,
        100,
        "09:30",
        {"destination": "college"},
    ),
    (
        "mr_latin",
        "Swargate varun Deccan la jayche aahe, lavkar",
        "Swargate Bus Stand",
        "Deccan Gymkhana",
        None,
        None,
        {"origin": "Swargate", "destination": "Deccan", "preferences": {"time": "high"}},
    ),
    (
        "mr_latin",
        "Kasba Ganpati javal sodha, donshe rupayat",
        None,
        "Kasba Ganpati Temple",
        200,
        None,
        {"destination": "Kasba Ganpati javal"},
    ),
]

NEUTRAL_PREFS = {
    "time": "normal",
    "cost": "normal",
    "safety": "normal",
    "crowd": "normal",
    "walk": "normal",
    "on_time": "normal",
}


def llm_answer(
    lang: str,
    origin: str | None,
    destination: str | None,
    budget: float | None,
    deadline: str | None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "language": lang,
        "origin": origin,
        "origin_is_current_location": False,
        "destination": destination,
        "depart_time": None,
        "depart_day_offset": 0,
        "arrive_by": deadline,
        "arrive_within_min": None,
        "max_cost_inr": budget,
        "max_walk_m": None,
        "avoid_modes": [],
        "only_modes": [],
        "preferences": dict(NEUTRAL_PREFS),
        "confidence": 0.9 if destination else 0.5,
    }
    for k, v in (overrides or {}).items():
        out[k] = {**NEUTRAL_PREFS, **v} if k == "preferences" else v
    return out


def build() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rng = random.Random(SEED)
    items: list[dict[str, Any]] = []
    answers: dict[str, Any] = {}
    names = list(PLACES)
    for group, patterns in PATTERNS.items():
        lang = LANG[group]
        for n in range(PER_GROUP):
            p = patterns[n % len(patterns)]
            text_t: str = p["t"]
            dest = rng.choice(names)
            origin = rng.choice([x for x in names if x not in (dest, COLLEGE)])
            budget = rng.choice(BUDGETS) if "{b}" in text_t else None
            hm = rng.choice(DEADLINES) if "{t}" in text_t else None
            o_txt = PLACES[origin][SCRIPT[group]]
            d_txt = PLACES[dest][SCRIPT[group]]
            text = text_t.format(
                o=o_txt,
                d=d_txt,
                b=budget_phrase(group, budget, rng) if budget else "",
                t=deadline_phrase(group, hm, rng) if hm else "",
            )
            text = " ".join(text.split()).replace(" ,", ",").replace(" .", ".").replace(" ?", "?")
            has_o = "{o}" in text_t
            has_d = "{d}" in text_t and not p.get("no_d")
            deadline = f"{hm[0]:02d}:{hm[1]:02d}" if hm else None
            iid = f"{group}_{n + 1:03d}"
            d_ans = d_txt + p.get("d_suffix", "") if has_d else None
            if has_d and p.get("d_near") and "d_suffix" not in p:
                d_ans = {
                    "en": f"near {d_txt}",
                    "hi": f"{d_txt} के पास",
                    "hinglish": f"{d_txt} ke paas",
                    "mr_latin": f"{d_txt} javal",
                }.get(group, d_txt)
            answers[iid] = {
                "source": "synthetic",
                "response": llm_answer(
                    lang,
                    o_txt + p.get("o_suffix", "") if has_o else None,
                    d_ans,
                    float(budget) if budget else None,
                    deadline,
                    {"preferences": p.get("prefs", {}), "avoid_modes": p.get("avoid", [])},
                ),
            }
            items.append(
                {
                    "id": iid,
                    "group": group,
                    "language": lang,
                    "text": text,
                    "expected": {
                        "origin": origin if has_o else "current_location",
                        "destination": dest if has_d else None,
                        "budget": float(budget) if budget else None,
                        "deadline": deadline,
                        "needs_clarification": not has_d,
                    },
                }
            )
    for k, (group, text, origin_n, dest_n, budget_v, deadline_v, over) in enumerate(HANDWRITTEN, start=1):
        iid = f"hand_{k:03d}"
        lang = LANG[group]
        answers[iid] = {
            "source": "synthetic",
            "response": llm_answer(lang, None, None, float(budget_v) if budget_v else None, deadline_v, over),
        }
        items.append(
            {
                "id": iid,
                "group": group,
                "language": lang,
                "text": text,
                "expected": {
                    "origin": origin_n or "current_location",
                    "destination": dest_n,
                    "budget": float(budget_v) if budget_v else None,
                    "deadline": deadline_v,
                    "needs_clarification": dest_n is None,
                },
            }
        )
    return items, answers


def main() -> int:
    items, answers = build()
    meta = {
        "description": "Conversation agent evaluation set (Doc 1 D15 step 3): travel queries in English, Hindi, "
        "Marathi and code-mixed text with the expected origin, destination, budget and deadline. Written from "
        "hand-written sentence patterns x Pune landmarks, plus hand-written queries (scripts/build_language_eval.py). "
        "Context: now 2026-11-12T07:40:00+05:30, user at Hinjewadi Phase 1, saved college = COEP. Not training data.",
        "now": "2026-11-12T07:40:00+05:30",
        "user_location": {"lat": 18.5913, "lon": 73.7389},
        "saved_places": {"college": {"name": COLLEGE, "lat": 18.5293, "lon": 73.8568, "city": "pune"}},
        "count": len(items),
    }
    EVAL_PATH.write_text(
        json.dumps({"meta": meta, "items": items}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    RESPONSES_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESPONSES_PATH.write_text(
        json.dumps(
            {
                "meta": {
                    "source": "synthetic",
                    "note": "What a correct parser LLM returns for each query (place text as written). NOT a "
                    "recording of a real model: replace with scripts/record_llm_responses.py when an LLM key "
                    "exists. CI replays these to test the code after the LLM.",
                },
                "responses": answers,
            },
            ensure_ascii=False,
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    groups: dict[str, int] = {}
    for it in items:
        groups[it["group"]] = groups.get(it["group"], 0) + 1
    print(f"{len(items)} queries {groups} -> {EVAL_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
