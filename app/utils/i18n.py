"""(+) en / hi / mr strings (Backend Guide §9 Agent 7 step 7, Frontend Guide i18n).

Message lookup with English fallback: warning banners, estimate labels, mode names, what-if labels, the
clarification question and the deterministic explanation templates (Agent 7). The templates are the
explanation itself until the LLM wording arrives (Phase 9), and stay the fallback when an LLM text fails the
number check. Every placeholder is filled from the facts list (app/agents/decision/explain.py), so a template
can never show a number that is not a fact. Numbers are written with ASCII digits in all three languages.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final, Literal, get_args

Lang = Literal["en", "hi", "mr"]
LANGUAGES: Final[tuple[str, ...]] = get_args(Lang)
FALLBACK: Final = "en"

MESSAGES: Final[dict[str, dict[str, str]]] = {
    "crowd_is_estimate": {
        "en": "Crowd levels are estimates.",
        "hi": "भीड़ का स्तर अनुमान है।",
        "mr": "गर्दीचा अंदाज आहे.",
    },
    "delay_is_estimate": {
        "en": "Delays are estimates.",
        "hi": "देरी अनुमानित है।",
        "mr": "उशीर अंदाजे आहे.",
    },
    "safety_is_estimate": {
        "en": "Safety scores are estimates.",
        "hi": "सुरक्षा स्कोर अनुमान है।",
        "mr": "सुरक्षितता गुण अंदाजे आहेत.",
    },
    "fare_is_estimate": {
        "en": "Auto and cab fares are estimates.",
        "hi": "ऑटो और कैब का किराया अनुमानित है।",
        "mr": "रिक्षा आणि कॅबचे भाडे अंदाजे आहे.",
    },
    "live_bus_missing": {
        "en": "Live bus positions are unavailable; times follow the timetable.",
        "hi": "बस की लाइव जानकारी उपलब्ध नहीं है; समय सारणी के अनुसार।",
        "mr": "बसची थेट माहिती उपलब्ध नाही; वेळापत्रकानुसार वेळा.",
    },
    "traffic_unavailable": {
        "en": "Live traffic is unavailable; road times are typical values.",
        "hi": "लाइव ट्रैफ़िक उपलब्ध नहीं है; सड़क का समय सामान्य अनुमान है।",
        "mr": "थेट वाहतूक माहिती उपलब्ध नाही; रस्त्याचा वेळ नेहमीचा अंदाज आहे.",
    },
    "llm_parse_failed": {
        "en": "We could not fully understand the request; please check the details.",
        "hi": "अनुरोध पूरी तरह समझ नहीं आया; कृपया विवरण जाँचें।",
        "mr": "विनंती पूर्ण समजली नाही; कृपया तपशील तपासा.",
    },
    "night_mode": {
        "en": "Night mode: safer routes are preferred.",
        "hi": "रात्रि मोड: सुरक्षित रास्तों को प्राथमिकता।",
        "mr": "रात्र मोड: सुरक्षित मार्गांना प्राधान्य.",
    },
    "estimate": {"en": "estimate", "hi": "अनुमान", "mr": "अंदाज"},
    "demo_ticket": {"en": "Demo ticket", "hi": "डेमो टिकट", "mr": "डेमो तिकीट"},
    # ------------------------------------------------------------ modes (journey labels)
    "mode.walk": {"en": "Walk", "hi": "पैदल", "mr": "चालत"},
    "mode.bus": {"en": "Bus", "hi": "बस", "mr": "बस"},
    "mode.metro": {"en": "Metro", "hi": "मेट्रो", "mr": "मेट्रो"},
    "mode.train": {"en": "Train", "hi": "ट्रेन", "mr": "ट्रेन"},
    "mode.auto": {"en": "Auto", "hi": "ऑटो", "mr": "रिक्षा"},
    "mode.cab": {"en": "Cab", "hi": "कैब", "mr": "कॅब"},
    "option": {"en": "This option", "hi": "यह विकल्प", "mr": "हा पर्याय"},
    # ------------------------------------------------------------ money and time of day
    "money": {"en": "Rs {amount}", "hi": "₹{amount}", "mr": "₹{amount}"},
    "money_approx": {"en": "about Rs {amount}", "hi": "लगभग ₹{amount}", "mr": "सुमारे ₹{amount}"},
    "time.morning": {"en": "{hm} AM", "hi": "सुबह {hm}", "mr": "सकाळी {hm}"},
    "time.noon": {"en": "{hm} PM", "hi": "दोपहर {hm}", "mr": "दुपारी {hm}"},
    "time.evening": {"en": "{hm} PM", "hi": "शाम {hm}", "mr": "संध्याकाळी {hm}"},
    "time.night": {"en": "{hm} PM", "hi": "रात {hm}", "mr": "रात्री {hm}"},
    "time.night_am": {"en": "{hm} AM", "hi": "रात {hm}", "mr": "रात्री {hm}"},
    # ------------------------------------------------------------ what-if labels (Agent 6)
    "whatif.now": {"en": "Leave now", "hi": "अभी निकलें", "mr": "आता निघा"},
    "whatif.offset": {"en": "Leave +{n} min", "hi": "+{n} मिनट बाद निकलें", "mr": "+{n} मिनिटांनी निघा"},
    "whatif.peak": {"en": "Peak", "hi": "पीक समय", "mr": "गर्दीची वेळ"},
    "whatif.after_peak": {"en": "After peak", "hi": "पीक के बाद", "mr": "गर्दीनंतर"},
    # ------------------------------------------------------------ conversation / errors
    "clarify.route": {
        "en": "Where are you starting from, and where do you want to go? You can also use the form.",
        "hi": "आप कहाँ से कहाँ जाना चाहते हैं? आप फ़ॉर्म भी इस्तेमाल कर सकते हैं।",
        "mr": "तुम्हाला कुठून कुठे जायचे आहे? तुम्ही फॉर्मही वापरू शकता.",
    },
    "clarify.destination": {
        "en": "Where do you want to go?",
        "hi": "आपको कहाँ जाना है?",
        "mr": "तुम्हाला कुठे जायचे आहे?",
    },
    "clarify.origin": {
        "en": "Where are you starting from?",
        "hi": "आप कहाँ से निकल रहे हैं?",
        "mr": "तुम्ही कुठून निघणार आहात?",
    },
    "clarify.not_found": {
        "en": 'I couldn\'t find "{place}". Can you name a landmark near it?',
        "hi": 'मुझे "{place}" नहीं मिला। क्या आप पास का कोई लैंडमार्क बता सकते हैं?',
        "mr": 'मला "{place}" सापडले नाही. जवळची एखादी खूण सांगाल का?',
    },
    "clarify.other_city": {
        "en": '"{place}" is in {city}, not {local}. Which place in {local} do you mean?',
        "hi": '"{place}" {city} में है, {local} में नहीं। {local} में कौन-सी जगह?',
        "mr": '"{place}" {city}मध्ये आहे, {local}मध्ये नाही. {local}मधील कोणती जागा?',
    },
    "city.pune": {"en": "Pune", "hi": "पुणे", "mr": "पुणे"},
    "city.mumbai": {"en": "Mumbai", "hi": "मुंबई", "mr": "मुंबई"},
    "city.nashik": {"en": "Nashik", "hi": "नासिक", "mr": "नाशिक"},
    "clarify.ambiguous": {
        "en": "Did you mean {a} or {b}?",
        "hi": "क्या आपका मतलब {a} है या {b}?",
        "mr": "तुम्हाला {a} म्हणायचे आहे की {b}?",
    },
    "clarify.asr_failed": {
        "en": "Sorry, I couldn't hear that clearly. Please type where you want to go.",
        "hi": "माफ़ कीजिए, साफ़ सुनाई नहीं दिया। कृपया लिखकर बताइए कि आपको कहाँ जाना है।",
        "mr": "माफ करा, नीट ऐकू आले नाही. कृपया कुठे जायचे आहे ते लिहून सांगा.",
    },
    "place.current_location": {"en": "My location", "hi": "मेरा स्थान", "mr": "माझे ठिकाण"},
    # ------------------------------------------------------------ trip alerts (Agent 9)
    "alert.title": {"en": "Trip update", "hi": "यात्रा अपडेट", "mr": "प्रवास अपडेट"},
    "alert.delay": {
        "en": "{route} is running about {delay} min late.",
        "hi": "{route} लगभग {delay} मिनट देरी से चल रही है।",
        "mr": "{route} सुमारे {delay} मिनिटे उशिराने धावत आहे.",
    },
    "alert.delay_rebook": {
        "en": "{route} is running about {delay} min late, so you may miss your {deadline} arrival. Find another route?",
        "hi": "{route} लगभग {delay} मिनट देरी से चल रही है, आप {deadline} तक शायद न पहुँचें। दूसरा रास्ता देखें?",
        "mr": "{route} सुमारे {delay} मिनिटे उशिराने धावत आहे, तुम्ही {deadline} पर्यंत कदाचित पोहोचणार नाही. दुसरा मार्ग पाहायचा?",
    },
    "error.routing_unavailable": {
        "en": "Route planning is temporarily unavailable. Please try again in a minute.",
        "hi": "रूट प्लानिंग अभी उपलब्ध नहीं है। कृपया एक मिनट बाद फिर कोशिश करें।",
        "mr": "मार्ग नियोजन सध्या उपलब्ध नाही. कृपया एका मिनिटाने पुन्हा प्रयत्न करा.",
    },
    "error.no_routes": {
        "en": "No route was found for this trip and time. Try a different time or nearby place.",
        "hi": "इस यात्रा और समय के लिए कोई रास्ता नहीं मिला। दूसरा समय या पास की जगह आज़माएँ।",
        "mr": "या प्रवासासाठी आणि वेळेसाठी मार्ग सापडला नाही. दुसरी वेळ किंवा जवळचे ठिकाण वापरून पहा.",
    },
    "error.outside_service_area": {
        "en": "We cover Pune, Mumbai and Nashik.",
        "hi": "हम पुणे, मुंबई और नासिक में सेवा देते हैं।",
        "mr": "आम्ही पुणे, मुंबई आणि नाशिकमध्ये सेवा देतो.",
    },
    "error.cross_city": {
        "en": "Trips are planned within one city. Choose a start and destination in the same city.",
        "hi": "यात्रा एक ही शहर के अंदर बनाई जाती है। शुरुआत और मंज़िल एक ही शहर में चुनें।",
        "mr": "प्रवास एकाच शहरात आखला जातो. सुरुवात आणि ठिकाण एकाच शहरातले निवडा.",
    },
    # ------------------------------------------------------------ explanation templates (Agent 7)
    "explain.best": {
        "en": "Best: {label}, {walk} m walk. {cost}, about {minutes} min, arriving around {arrive}.",
        "hi": "सबसे अच्छा: {label}, {walk} मीटर पैदल। {cost}, लगभग {minutes} मिनट, {arrive} के आसपास पहुँचेंगे।",
        "mr": "सर्वोत्तम: {label}, {walk} मीटर चालणे. {cost}, सुमारे {minutes} मिनिटे, {arrive} च्या सुमारास पोहोचाल.",
    },
    "explain.best_no_walk": {
        "en": "Best: {label}. {cost}, about {minutes} min, arriving around {arrive}.",
        "hi": "सबसे अच्छा: {label}। {cost}, लगभग {minutes} मिनट, {arrive} के आसपास पहुँचेंगे।",
        "mr": "सर्वोत्तम: {label}. {cost}, सुमारे {minutes} मिनिटे, {arrive} च्या सुमारास पोहोचाल.",
    },
    "explain.best_short": {
        "en": "Best: {label}. {cost}, about {minutes} min.",
        "hi": "सबसे अच्छा: {label}। {cost}, लगभग {minutes} मिनट।",
        "mr": "सर्वोत्तम: {label}. {cost}, सुमारे {minutes} मिनिटे.",
    },
    "explain.deadline_ok": {
        "en": "That is before your {deadline} deadline.",
        "hi": "यह आपकी {deadline} की समय-सीमा से पहले है।",
        "mr": "हे तुमच्या {deadline} च्या वेळेआधी आहे.",
    },
    "explain.on_time": {
        "en": "{pct}% chance to be on time.",
        "hi": "समय पर पहुँचने की संभावना {pct}% है।",
        "mr": "वेळेवर पोहोचण्याची शक्यता {pct}% आहे.",
    },
    "explain.removed.over_budget": {
        "en": "{label} was removed: {cost} is over your {limit} limit.",
        "hi": "{label} हटाया गया: {cost} आपकी {limit} की सीमा से ज़्यादा है।",
        "mr": "{label} काढले: {cost} तुमच्या {limit} मर्यादेपेक्षा जास्त आहे.",
    },
    "explain.removed.too_late": {
        "en": "{label} was removed: it arrives around {arrive}, after your {deadline} deadline.",
        "hi": "{label} हटाया गया: यह लगभग {arrive} पहुँचेगा, आपकी {deadline} की समय-सीमा के बाद।",
        "mr": "{label} काढले: ते सुमारे {arrive} ला पोहोचते, तुमच्या {deadline} च्या वेळेनंतर.",
    },
    "explain.removed.over_walk_limit": {
        "en": "{label} was removed: {walk} m of walking is over your {limit} m limit.",
        "hi": "{label} हटाया गया: {walk} मीटर पैदल चलना आपकी {limit} मीटर की सीमा से ज़्यादा है।",
        "mr": "{label} काढले: {walk} मीटर चालणे तुमच्या {limit} मीटर मर्यादेपेक्षा जास्त आहे.",
    },
    "explain.removed.low_on_time_prob": {
        "en": "{label} was removed: only {pct}% chance to be on time, below your {min_pct}%.",
        "hi": "{label} हटाया गया: समय पर पहुँचने की संभावना केवल {pct}% है, आपकी {min_pct}% से कम।",
        "mr": "{label} काढले: वेळेवर पोहोचण्याची शक्यता फक्त {pct}% आहे, तुमच्या {min_pct}% पेक्षा कमी.",
    },
    "explain.removed.low_on_time_prob_soft": {
        "en": "{label} was removed: it is unlikely to arrive on time.",
        "hi": "{label} हटाया गया: इसके समय पर पहुँचने की संभावना कम है।",
        "mr": "{label} काढले: ते वेळेवर पोहोचण्याची शक्यता कमी आहे.",
    },
    "explain.next_bus.wait": {
        "en": "Tip: wait {wait} min for the next bus, it should be less crowded.",
        "hi": "सुझाव: अगली बस के लिए {wait} मिनट रुकें, उसमें भीड़ कम होनी चाहिए।",
        "mr": "सूचना: पुढच्या बससाठी {wait} मिनिटे थांबा, तिच्यात गर्दी कमी असावी.",
    },
    "explain.next_bus.wait_schedule": {
        "en": "Tip: the next bus may be less crowded (timetable estimate); waiting {wait} min is an option.",
        "hi": "सुझाव: अगली बस में भीड़ कम हो सकती है (समय सारणी का अनुमान); {wait} मिनट रुकना एक विकल्प है।",
        "mr": "सूचना: पुढच्या बसमध्ये गर्दी कमी असू शकते (वेळापत्रकाचा अंदाज); {wait} मिनिटे थांबणे हा पर्याय आहे.",
    },
    "explain.none.over_budget": {
        "en": "No route fits all your limits. Cheapest route is {cost}, over your {limit} limit.",
        "hi": "कोई भी रास्ता आपकी सभी सीमाओं में नहीं आता। सबसे सस्ता रास्ता {cost} का है, आपकी {limit} की सीमा से ज़्यादा।",
        "mr": "तुमच्या सर्व मर्यादांमध्ये बसणारा मार्ग नाही. सर्वात स्वस्त मार्ग {cost} चा आहे, तुमच्या {limit} मर्यादेपेक्षा जास्त.",
    },
    "explain.none.too_late": {
        "en": "No route fits all your limits. Fastest route arrives around {arrive}, after your {deadline} deadline.",
        "hi": "कोई भी रास्ता आपकी सभी सीमाओं में नहीं आता। सबसे तेज़ रास्ता लगभग {arrive} पहुँचता है, आपकी {deadline} की समय-सीमा के बाद।",
        "mr": "तुमच्या सर्व मर्यादांमध्ये बसणारा मार्ग नाही. सर्वात जलद मार्ग सुमारे {arrive} ला पोहोचतो, तुमच्या {deadline} च्या वेळेनंतर.",
    },
    "explain.none.over_walk_limit": {
        "en": "No route fits all your limits. The route with the least walking has {walk} m, over your {limit} m limit.",
        "hi": "कोई भी रास्ता आपकी सभी सीमाओं में नहीं आता। सबसे कम पैदल वाले रास्ते में {walk} मीटर चलना है, आपकी {limit} मीटर की सीमा से ज़्यादा।",
        "mr": "तुमच्या सर्व मर्यादांमध्ये बसणारा मार्ग नाही. सर्वात कमी चालण्याच्या मार्गात {walk} मीटर चालावे लागते, तुमच्या {limit} मीटर मर्यादेपेक्षा जास्त.",
    },
    "explain.none.low_on_time_prob": {
        "en": "No route fits all your limits. The most reliable route has a {pct}% chance to be on time, below your {min_pct}%.",
        "hi": "कोई भी रास्ता आपकी सभी सीमाओं में नहीं आता। सबसे भरोसेमंद रास्ते के समय पर पहुँचने की संभावना {pct}% है, आपकी {min_pct}% से कम।",
        "mr": "तुमच्या सर्व मर्यादांमध्ये बसणारा मार्ग नाही. सर्वात विश्वासार्ह मार्गाची वेळेवर पोहोचण्याची शक्यता {pct}% आहे, तुमच्या {min_pct}% पेक्षा कमी.",
    },
    "explain.none.low_on_time_prob_soft": {
        "en": "No route fits all your limits: none is likely to arrive on time.",
        "hi": "कोई भी रास्ता आपकी सभी सीमाओं में नहीं आता: किसी के भी समय पर पहुँचने की संभावना ज़्यादा नहीं है।",
        "mr": "तुमच्या सर्व मर्यादांमध्ये बसणारा मार्ग नाही: कोणताही मार्ग वेळेवर पोहोचण्याची शक्यता कमी आहे.",
    },
    "explain.closest": {
        "en": "Closest option: {label}.",
        "hi": "सबसे नज़दीकी विकल्प: {label}।",
        "mr": "सर्वात जवळचा पर्याय: {label}.",
    },
}


def t(key: str, lang: str = FALLBACK, **values: object) -> str:
    """Message in the language (English when missing); unknown keys come back as the key itself."""
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    text = entry.get(lang) or entry[FALLBACK]
    return text.format(**values) if values else text


def lang_or_default(lang: str | None) -> str:
    return lang if lang in LANGUAGES else FALLBACK


def format_money(amount: float, lang: str, approx: bool = False) -> str:
    """Whole rupees: Rs 35 (en), ₹35 (hi/mr); approx (auto/cab estimates) adds about / लगभग / सुमारे."""
    return t("money_approx" if approx else "money", lang, amount=f"{round(amount):d}")


def format_clock(when: datetime, lang: str) -> str:
    """12-hour clock: 8:35 AM (en), सुबह 8:35 (hi), सकाळी 8:35 (mr). The datetime should be IST."""
    h, m = when.hour, when.minute
    hm = f"{(h % 12) or 12}:{m:02d}"
    if h < 5:
        key = "time.night_am"
    elif h < 12:
        key = "time.morning"
    elif h < 16:
        key = "time.noon"
    elif h < 20:
        key = "time.evening"
    else:
        key = "time.night"
    return t(key, lang, hm=hm)
