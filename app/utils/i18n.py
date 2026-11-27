"""(+) en / hi / mr strings (Backend Guide §9 Agent 7 step 7, Frontend Guide i18n).

Skeleton: message lookup with English fallback, used for warning banners and estimate labels. The explanation
templates (the deterministic fallback when the LLM text fails the number check) are added in Phase 11.
"""

from __future__ import annotations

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
}


def t(key: str, lang: str = FALLBACK, **values: object) -> str:
    """Message in the language (English when missing); unknown keys come back as the key itself."""
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    text = entry.get(lang) or entry[FALLBACK]
    return text.format(**values) if values else text
