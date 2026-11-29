"""Deterministic offline command parser.

This is intentionally conservative: it extracts only what the shopkeeper said
and never invents prices or quantities. The AI provider is optional and always
falls back to this parser. It supports English, Tanglish/Hinglish patterns and
the Tamil, Hindi and Telugu scripts for the commands in the demo library.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Customer, Product, ProductAlias, Shop, Supplier
from ..utils.money import rupees_to_paise
from .common import normalize_unit

NUMBER_WORDS = {
    # English
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50,
    "hundred": 100, "half": 0.5,
    # Tamil / Tanglish
    "oru": 1, "onnu": 1, "rendu": 2, "irandu": 2, "moonu": 3, "naalu": 4,
    "anju": 5, "aaru": 6, "ezhu": 7, "ettu": 8, "onbadhu": 9, "pathu": 10,
    "patthu": 10,
    # Hindi / Hinglish
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5,
    "panch": 5, "chhe": 6, "cheh": 6, "saat": 7, "aath": 8, "nau": 9,
    "das": 10, "bees": 20,
    # Telugu
    "okati": 1, "moodu": 3, "naalugu": 4, "aidu": 5, "edu": 7,
    "enimidi": 8, "tommidi": 9, "padi": 10,
    # Tamil script
    "ஒரு": 1, "ஒன்று": 1, "இரண்டு": 2, "மூன்று": 3, "நான்கு": 4,
    "ஐந்து": 5, "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10,
    # Hindi script
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "बीस": 20,
    # Telugu script
    "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5,
    "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10, "ఇరవై": 20,
}

SCRIPT_NAME_ALIASES = {
    "ரமேஷ்": "ramesh", "రమేష్": "ramesh", "रमेश": "ramesh",
    "செல்வி": "selvi", "సెల్వి": "selvi", "सेल्वी": "selvi",
    "குமார்": "kumar", "కుమార్": "kumar", "कुमार": "kumar",
    "மீனா": "meena", "మీనా": "meena", "मीना": "meena",
    "லக்ஷ்மி": "lakshmi", "లక్ష్మి": "lakshmi", "लक्ष्मी": "lakshmi",
    "குமார் டிரேடர்ஸிடமிருந்து": "kumar traders from",
    "குமார் டிரேடர்ஸ் இடமிருந்து": "kumar traders from",
    "குமார் டிரேடர்ஸுக்கு": "kumar traders",
    "குமார் டிரேடர்ஸ": "kumar traders",
    "குமார் டிரேடர்ஸ்": "kumar traders",
    "కుమార్ ట్రేడర్స్ నుండి": "kumar traders from",
    "కుమార్ ట్రేడర్స్‌కు": "kumar traders",
    "కుమార్ ట్రేడర్స్": "kumar traders",
    "कुमार ट्रेडर्स से": "kumar traders from",
    "कुमार ट्रेडर्स": "kumar traders",
    "ஆனந்த் டிஸ்ட்ரிபியூட்டர்ஸிடமிருந்து": "anand distributors from",
    "ஆனந்த் டிஸ்ட்ரிபியூட்டர்ஸுக்கு": "anand distributors",
    "ஆனந்த் டிஸ்ட்ரிபியூட்டர்ஸ்": "anand distributors",
    "ఆనంద్ డిస్ట్రిబ్యూటర్స్ నుండి": "anand distributors from",
    "ఆనంద్ డిస్ట్రిబ్యూటర్స్": "anand distributors",
    "आनंद डिस्ट्रीब्यूटर्स से": "anand distributors from",
    "आनंद डिस्ट्रीब्यूटर्स": "anand distributors",
    "ஸ்ரீ முருகன் ஹோல்சேலிடமிருந்து": "sri murugan wholesale from",
    "ஸ்ரீ முருகன் ஹோல்சேல்": "sri murugan wholesale",
    "శ్రీ మురుగన్ హోల్సేల్": "sri murugan wholesale",
    "श्री मुरुगन होलसेल": "sri murugan wholesale",
    "ரமேஷுக்கு": "ramesh", "రమేష్‌కు": "ramesh", "రమేష్కు": "ramesh", "रमेश को": "ramesh",
    "செல்விக்கு": "selvi", "సెల్వికి": "selvi", "सेल्वी को": "selvi",
}

UNIT_WORDS = {
    "kg", "kgs", "kilo", "kilos", "kilogram", "kilograms", "g", "gm", "gms",
    "gram", "grams", "l", "lt", "ltr", "litre", "liter", "litres", "liters",
    "ml", "packet", "packets", "pack", "packs", "pkt", "pkts", "piece",
    "pieces", "pcs", "pc", "dozen", "dozens", "bag", "bags", "bottle",
    "bottles", "box", "boxes", "unit", "units", "கிலோ", "கிலோகிராம்", "லிட்டர்", "பாக்கெட்",
    "किलो", "किलोग्राम", "लीटर", "पैकेट", "కిలో", "కిలోల", "కిలోగ్రాములు", "లీటర్", "ప్యాకెట్", "ప్యాకెట్లు",
}

EXPENSE_KEYWORDS = {
    "rent": "Rent",
    "किराया": "Rent",
    "வாடகை": "Rent",
    "అద్దె": "Rent",
    "electricity": "Electricity",
    "current bill": "Electricity",
    "power bill": "Electricity",
    "बिजली": "Electricity",
    "மின்சார": "Electricity",
    "కరెంట్": "Electricity",
    "కరెంటు": "Electricity",
    "transport": "Transport",
    "auto": "Transport",
    "fuel": "Transport",
    "diesel": "Transport",
    "petrol": "Transport",
    "भाड़ा": "Transport",
    "डीजल": "Transport",
    "पेट्रोल": "Transport",
    "ஆட்டோ": "Transport",
    "பெட்ரோல்": "Transport",
    "రవాణా": "Transport",
    "పెట్రోల్": "Transport",
    "wages": "Wages",
    "salary": "Wages",
    "staff": "Wages",
    "मजदूरी": "Wages",
    "वेतन": "Wages",
    "சம்பளம்": "Wages",
    "జీతం": "Wages",
    "packaging": "Packaging",
    "covers": "Packaging",
    "maintenance": "Maintenance",
    "repair": "Maintenance",
    "expense": "Miscellaneous",
    "bill": "Miscellaneous",
    "बिल": "Miscellaneous",
    "खर्च": "Miscellaneous",
    "பில்": "Miscellaneous",
    "செலவு": "Miscellaneous",
    "బిల్లు": "Miscellaneous",
    "ఖర్చు": "Miscellaneous",
}

LANGUAGE_HINTS = {
    "english": "en", "tamil": "ta", "தமிழ்": "ta", "hindi": "hi", "हिन्दी": "hi",
    "telugu": "te", "తెలుగు": "te",
}


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[₹]", " rs ", text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?<!\d)\.|\.(?!\d)|[,;!?\"()\[\]{}।]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _detect_language(text: str) -> str:
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    words = set(re.findall(r"[a-z]+", text.lower()))
    cues = {
        "ta": {"evlo", "evvalavu", "ethana", "ethanai", "irukku", "iruku", "irukkuthu", "irukka", "venum", "pannu", "sollu", "kodu", "kudu", "kadan", "rendu", "podhum", "enna"},
        "hi": {"kitna", "kitne", "kitni", "bacha", "kharida", "becha", "karo", "paanch", "dikhao"},
        "te": {"entha", "entho", "undi", "unnai", "konna", "ammudu", "chey", "cheyandi", "ivvu"},
    }
    scores = {language: len(words & markers) for language, markers in cues.items()}
    best = max(scores.values())
    matches = [language for language, score in scores.items() if score == best and score > 0]
    if len(matches) == 1:
        return matches[0]
    if matches:
        return "mixed"
    return "en"


_TANGLISH_STOCK_QUESTION = re.compile(
    r"\b(?:evlo|evvalavu|ethana|ethanai|irukku|iruku|irukkuthu|irukka)\b"
    r"|\b(?:price|rate|vilai)\s+enna\b"
)
_OTHER_ROMAN_STOCK_QUESTION = re.compile(r"\b(?:kitna|kitne|kitni|entha|entho)\b")

# Expand only a known alias, not arbitrary product names or guessed spellings.
_PRODUCT_ALIAS_VARIANTS = {"sarkkarai": ("sarkarai",)}


def _find_all_products(db: Session, shop: Shop) -> list[tuple[str, Product]]:
    products = list(db.scalars(select(Product).where(Product.shop_id == shop.id)))
    entries: list[tuple[str, Product]] = []
    for product in products:
        entries.append((product.name, product))
        for alias in db.scalars(select(ProductAlias).where(ProductAlias.product_id == product.id)):
            entries.append((alias.alias, product))
    exact_names = {name.lower() for name, _ in entries}
    entries.extend([
        (variant, product)
        for name, product in entries
        for variant in _PRODUCT_ALIAS_VARIANTS.get(name.lower(), ())
        if variant not in exact_names
    ])
    entries.sort(key=lambda row: len(row[0]), reverse=True)
    return entries


def _product_mentions(text: str, entries: list[tuple[str, Product]]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for alias, product in entries:
        pattern = re.compile(r"(?<!\w)" + re.escape(alias.lower()) + r"(?!\w)", re.UNICODE)
        for match in pattern.finditer(text):
            start, end = match.span()
            if any(not (end <= a or start >= b) for a, b in occupied):
                continue
            found.append({"product": product, "alias": alias, "start": start, "end": end})
            occupied.append((start, end))
    found.sort(key=lambda row: row["start"])
    return found


def _number_at(text: str, start: int, end: int) -> tuple[Decimal, int, int] | None:
    """Find the last numeric expression in a text slice."""
    slice_ = text[start:end]
    matches = list(re.finditer(r"(\d+(?:\.\d+)?)", slice_))
    candidates: list[tuple[int, int, Decimal]] = []
    for match in matches:
        candidates.append((start + match.start(), start + match.end(), Decimal(match.group(1))))
    for word, value in NUMBER_WORDS.items():
        for match in re.finditer(r"(?<!\w)" + re.escape(word) + r"(?!\w)", slice_):
            candidates.append((start + match.start(), start + match.end(), Decimal(str(value))))
    if not candidates:
        return None
    candidates.sort(key=lambda row: row[0])
    return candidates[-1][2], candidates[-1][0], candidates[-1][1]


def _unit_after(text: str, start: int, limit: int = 24) -> str | None:
    snippet = text[start : start + limit]
    for token in snippet.split():
        cleaned = token.strip()
        if cleaned in UNIT_WORDS:
            return normalize_unit(cleaned)
    return None


def _paid_span(text: str) -> tuple[int, int] | None:
    """Character span of an amount that was paid, so it is never read as a price."""
    match = re.search(r"\bpaid\s+(?:rs\s*)?(\d+(?:\.\d+)?)", text)
    if match:
        return match.start(1), match.end(1)
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:rupees?|rs)\s+(?:paid|given)", text)
    if match:
        return match.start(1), match.end(1)
    return None


def _price_after(text: str, start: int, end: int) -> tuple[int | None, int, int]:
    slice_ = text[start:end]
    paid = _paid_span(text)
    currency = r"(?:rupees?|rs|ரூபாய்க்கு|ரூபாய்|रुपये|रुपए|రూపాయలకు|రూపాయలు)"
    patterns = [
        r"(?:at|for|@)\s*(?:rs\s*)?(\d+(?:\.\d+)?)",
        rf"(\d+(?:\.\d+)?)\s*{currency}\s*(?:each|per|में|க்கு|కు)?",
        r"(\d+(?:\.\d+)?)\s*(?:each|per)",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, slice_):
            span_start, span_end = start + match.start(1), start + match.end(1)
            # "paid 1000 rupees" is the amount settled, not the unit price of
            # the goods; reading it as a price inflates the transaction total.
            if paid and span_start < paid[1] and span_end > paid[0]:
                continue
            value = int(rupees_to_paise(Decimal(match.group(1))))
            return value, span_start, span_end
    return None, -1, -1


def _known_party(text: str, names: list[str]) -> str | None:
    best: tuple[int, int, str] | None = None
    for name in sorted(names, key=len, reverse=True):
        pattern = re.compile(r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", re.UNICODE)
        match = pattern.search(text)
        if match:
            candidate = (match.start(), -len(name), name)
            if best is None or candidate < best:
                best = candidate
    return best[2] if best else None


def _unknown_party(text: str, direction: str) -> str | None:
    patterns = []
    if direction == "customer":
        patterns = [
            r"\bto\s+(.{1,80}?)(?=\s+(?:on|for|via|by|with|credit|cash|upi|rs|today|and)\b|$)",
            r"([a-z][a-z'-]{1,25})[- ]ku\b",
            r"([a-z][a-z'-]{1,25})\s+ko\b",
            r"(?:^|\s)([\u0B80-\u0BFF]+?)வுக்கு(?=\s|$)",
        ]
    else:
        patterns = [
            r"\bfrom\s+([a-z][a-z .&'-]{1,40}?)(?=\s+(?:paid|and|for|at|via|by)\b|$)",
            r"([a-z][a-z .&'-]{1,40}?)\s+(?:paid|ki)\b",
        ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            candidate = match.group(1).strip(" .-")
            valid = is_customer_name(candidate) if direction == "customer" else bool(candidate)
            if valid and not (set(candidate.split()) & {"credit", "cash", "upi", "rupees", "rs"}):
                return candidate.title()
    return None


def is_customer_name(value: str) -> bool:
    return (
        1 <= len(value) <= 80
        and any(ch.isalpha() for ch in value)
        and all(ch.isalpha() or unicodedata.category(ch).startswith("M") or ch in " .'-’" for ch in value)
    )


def explicit_new_customer_name(text: str) -> str | None:
    normalized = _normalize(text)
    patterns = (
        r"(?:add(?: a)?|create|new)\s+(?:new\s+)?customer\s+(?:(?:named|called)\s+)?(.+)",
        r"customer\s+(.+?)\s+add\s+pannu",
        r"(?:புதிய\s+)?வாடிக்கையாளர்\s+(.+?)\s+சேர்க்கவும்",
    )
    for pattern in patterns:
        matched = re.fullmatch(pattern, normalized)
        if matched and is_customer_name(name := matched[1].strip()):
            return name.title()
    return None


_UNIT_PATTERN = (
    r"kg|kgs|kilo|kilos|kilogram|kilograms|g|gm|gms|gram|grams|l|lt|ltr|litre|liter|"
    r"litres|liters|ml|packet|packets|pack|packs|pkt|pkts|piece|pieces|pcs|pc|dozen|"
    r"bag|bags|bottle|bottles|box|boxes|unit|units"
)

_CANDIDATE_STOPWORDS = {
    "to", "from", "for", "at", "on", "in", "and", "the", "a", "an", "credit", "cash",
    "upi", "rs", "rupees", "each", "kilo", "kg", "packet", "packets", "piece",
    "pieces", "some", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "of", "with", "by", "paid", "podu", "vitt", "diya", "kudutha",
}


def _unknown_product_candidate(text: str) -> str | None:
    """Best-effort noun extraction when a write command names an unknown item."""
    patterns = (
        rf"\b(?:sold|sell|selling|bought|buy|buying|purchase[ds]?|purchasing)\s+"
        rf"(?:\d+(?:\.\d+)?|[a-z]+)\s*(?:(?:{_UNIT_PATTERN})\s+)?(?:of\s+)?([a-z][a-z'-]{{2,30}})",
        rf"\b(?:sold|sell|bought|buy|purchase[ds]?)\s+([a-z][a-z'-]{{2,30}})\s+(?:{_UNIT_PATTERN})\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            candidate = match.group(1).strip("'-")
            if candidate and candidate not in _CANDIDATE_STOPWORDS:
                return candidate
    return None


def _payment_method(text: str, default: str) -> str:
    if any(
        word in text
        for word in (
            "credit", "udhaar", "udhar", "उधारी", "उधार", "kadan", "baaki",
            "பாக்கி", "கடன", "கடன்", "அப்பு", "అప్పు",
        )
    ):
        return "credit"
    if any(word in text for word in ("upi", "gpay", "google pay", "phonepe", "phone pe", "paytm", "online", "யுபிஐ", "यूपीआई", "యూపీఐ")):
        return "upi"
    if any(word in text for word in ("cash", "rokkam", "ரொக்கம்", "பணம்", "नकद", "नगद", "నగదు")):
        return "cash"
    if any(word in text for word in ("unpaid", "not paid", "balance")):
        return "unpaid"
    return default


def _amount_paid(text: str) -> int | None:
    span = _paid_span(text)
    if span is None:
        return None
    return int(rupees_to_paise(Decimal(text[span[0] : span[1]])))


def _expense_category(text: str) -> str:
    for keyword, category in EXPENSE_KEYWORDS.items():
        if keyword in text:
            return category
    return "Miscellaneous"


def _base_intent(language: str) -> dict[str, Any]:
    return {
        "intent": "UNKNOWN",
        "language": language,
        "customer_name": None,
        "supplier_name": None,
        "items": [],
        "payment_method": None,
        "amount_paid_paise": None,
        "discount_paise": 0,
        "amount_paise": None,
        "category": None,
        "description": None,
        "screen": None,
        "missing_fields": [],
        "clarification_question": None,
        "confidence": 0.55,
    }


def _canonicalize_names(text: str) -> str:
    for script, latin in sorted(SCRIPT_NAME_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        text = text.replace(script, latin)
    return text


def parse_local(text: str, db: Session, shop: Shop) -> dict[str, Any]:
    raw = text.strip()
    normalized = _canonicalize_names(_normalize(raw))
    language = _detect_language(normalized)
    result = _base_intent(language)
    entries = _find_all_products(db, shop)
    mentions = _product_mentions(normalized, entries)
    customers = [c.name for c in db.scalars(select(Customer).where(Customer.shop_id == shop.id))]
    suppliers = [s.name for s in db.scalars(select(Supplier).where(Supplier.shop_id == shop.id))]

    # Language command
    if "switch to" in normalized or "language" in normalized or "பாஷை" in normalized:
        for word, code in LANGUAGE_HINTS.items():
            if word in normalized:
                result.update({"intent": "CHANGE_LANGUAGE", "language": code})
                return result
        result.update(
            {
                "intent": "CHANGE_LANGUAGE",
                "missing_fields": ["language"],
                "clarification_question": "Which language should I use: English, Tamil, Hindi or Telugu?",
            }
        )
        return result

    if normalized in ("help", "what can you do", "commands", "show commands") or "what can i say" in normalized:
        result["intent"] = "HELP"
        return result

    # Hands-free assistant controls. These are handled by the app; the backend
    # returns a structured action so a spoken command can drive the UI.
    if any(
        phrase in normalized
        for phrase in (
            "start listening", "listen to me", "wake up", "start voice",
            "voice mode on", "start the assistant", "start assistant",
            "hey voiceledger", "hey voice ledger", "ok voiceledger",
        )
    ):
        result["intent"] = "START_LISTENING"
        return result

    if any(
        phrase in normalized
        for phrase in (
            "stop listening", "go to sleep", "go sleep", "sleep now",
            "voice mode off", "stop the assistant", "stop assistant",
            "band karo", "pothum", "podhum", "niruthu",
        )
    ):
        result["intent"] = "STOP_LISTENING"
        return result

    # Spoken navigation. Only screen nouns count here so "show today's sales"
    # still answers with numbers instead of jumping to the Reports tab.
    nav_targets = {
        "home": "Home", "dashboard": "Home",
        "inventory": "Inventory", "inventory screen": "Inventory",
        "inventory tab": "Inventory", "stock screen": "Inventory",
        "khata": "Khata", "khata screen": "Khata", "khata tab": "Khata",
        "ledger": "Khata", "ledger screen": "Khata",
        "reports": "Reports", "report screen": "Reports", "reports tab": "Reports",
        "insights screen": "Reports",
        "expenses": "Expenses", "expenses screen": "Expenses", "expenses tab": "Expenses",
        "alerts": "Alerts", "alerts screen": "Alerts", "alerts tab": "Alerts",
        "settings": "Settings", "settings screen": "Settings", "settings tab": "Settings",
        "voice screen": "Voice", "assistant screen": "Voice",
    }
    nav_verbs = ("open", "go to", "goto", "take me to", "switch to", "navigate to", "launch")
    if any(verb in normalized for verb in nav_verbs):
        for phrase, screen in sorted(nav_targets.items(), key=lambda item: len(item[0]), reverse=True):
            if phrase in normalized:
                result["intent"] = "OPEN_SCREEN"
                result["screen"] = screen
                return result

    if any(word in normalized for word in ("cancel last", "undo", "reverse", "cancel the last")):
        result["intent"] = "REVERSE_TRANSACTION"
        return result

    if any(phrase in normalized for phrase in ("daily closing", "closing summary", "end of day", "galla", "cash drawer")):
        result["intent"] = "GET_DAILY_CLOSING"
        return result

    if any(phrase in normalized for phrase in ("recent transactions", "last transactions", "last 5", "recent sales", "transaction history")):
        result["intent"] = "GET_RECENT_TRANSACTIONS"
        return result

    if any(phrase in normalized for phrase in ("list products", "show products", "all products", "show inventory", "all items", "what items do i have")):
        result["intent"] = "LIST_PRODUCTS"
        return result

    if any(phrase in normalized for phrase in ("list customers", "show customers", "all customers")):
        result["intent"] = "LIST_CUSTOMERS"
        return result

    if any(phrase in normalized for phrase in ("list suppliers", "show suppliers", "all suppliers")):
        result["intent"] = "LIST_SUPPLIERS"
        return result

    if any(phrase in normalized for phrase in ("expense summary", "today's expenses", "todays expenses", "how much did i spend", "total expenses")):
        result["intent"] = "GET_EXPENSE_SUMMARY"
        return result

    # Query intents are checked before write intents.
    if any(phrase in normalized for phrase in ("low stock", "low-stock", "out of stock", "reorder", "restock", "which items are out", "show low", "குறைந்த சரக்கு", "குறைந்த ஸ்டாக்", "ஸ்டாக் குறைவாக", "कम स्टॉक", "తక్కువ స్టాక్")):
        result["intent"] = "CHECK_LOW_STOCK"
        return result

    write_verbs = ("sold", "sell", "bought", "purchase", "purchased", "update", "change", "set", "delete", "remove", "விற்ற", "வாங்க", "बेच", "खरीद", "अम्मा", "అమ్మ", "కొన్న")
    if mentions and not any(w in normalized for w in write_verbs) and (
        _TANGLISH_STOCK_QUESTION.search(normalized)
        or _OTHER_ROMAN_STOCK_QUESTION.search(normalized)
        or any(phrase in normalized for phrase in ("how much", "available", "in stock", "stock of", "do i have", "price of", "rate of", "cost of", "எவ்வளவு", "இருக்கு", "இருக்கிறது", "எத்தனை", "कितना", "कितनी", "कितने", "स्टॉक", "उपलब्ध", "ఎంత", "స్టాక్", "ఉంది", "ఉన్నాయి"))
    ):
        result["intent"] = "CHECK_STOCK"
        result["items"] = [{"product_name": mention["product"].name} for mention in mentions]
        return result

    if any(word in normalized for word in ("owe", "owes", "balance", "due", "outstanding", "khata")):
        if any(name.lower() in normalized for name in suppliers) or "supplier" in normalized or "payable" in normalized:
            result["intent"] = "CHECK_SUPPLIER_BALANCE"
            result["supplier_name"] = _known_party(normalized, suppliers)
        else:
            result["intent"] = "CHECK_CUSTOMER_BALANCE"
            result["customer_name"] = _known_party(normalized, customers)
        return result

    if any(phrase in normalized for phrase in ("sales summary", "today's sales", "todays sales", "how much profit", "profit", "report", "summary", "insight", "top selling", "best seller", "sells the most", "this week", "this month")):
        if "profit" in normalized:
            result["intent"] = "GET_PROFIT_SUMMARY"
        elif "insight" in normalized or "restock" in normalized or "best seller" in normalized or "sells the most" in normalized:
            result["intent"] = "GET_BUSINESS_INSIGHTS"
        elif "report" in normalized or "summary" in normalized:
            result["intent"] = "GET_BUSINESS_REPORT"
        else:
            result["intent"] = "GET_SALES_SUMMARY"
        return result

    # Expense
    expense_word = any(word in normalized for word in EXPENSE_KEYWORDS)
    expense_verb = any(word in normalized for word in ("paid", "pay", "spent", "expense", "bill", "दिया", "दी", "खर्च", "செலவு", "பில்", "கொடுத்தேன்", "செலுத்தினேன்", "చెల్లించాను", "కట్టాను", "ఖర్చు"))
    if expense_word and expense_verb:
        amount_match = re.search(r"(\d+(?:\.\d+)?)", normalized)
        result.update(
            {
                "intent": "CREATE_EXPENSE",
                "category": _expense_category(normalized),
                "description": raw[:200],
                "amount_paise": int(rupees_to_paise(Decimal(amount_match.group(1)))) if amount_match else None,
                "payment_method": _payment_method(normalized, "cash"),
            }
        )
        if result["amount_paise"] is None:
            result["missing_fields"] = ["amount"]
            result["clarification_question"] = "How much was the expense?"
        return result

    # Account payment
    known_customer = _known_party(normalized, customers)
    known_supplier = _known_party(normalized, suppliers)
    payment_verb = any(
        word in normalized for word in ("paid", "payment", "collected", "received")
    )
    if payment_verb and (known_customer or known_supplier) and not mentions:
        amount_match = (
            re.search(r"paid\s+(?:rs\s*)?(\d+(?:\.\d+)?)", normalized)
            or re.search(r"(\d+(?:\.\d+)?)\s*(?:rupees?|rs)", normalized)
            or re.search(r"(\d+(?:\.\d+)?)", normalized)
        )
        if known_supplier and (not known_customer or len(known_supplier) > len(known_customer)):
            result.update({"intent": "RECORD_SUPPLIER_PAYMENT", "supplier_name": known_supplier})
        else:
            result.update({"intent": "RECORD_CUSTOMER_PAYMENT", "customer_name": known_customer})
        result["amount_paise"] = int(rupees_to_paise(Decimal(amount_match.group(1)))) if amount_match else None
        result["payment_method"] = _payment_method(normalized, "cash")
        if result["amount_paise"] is None:
            result["missing_fields"] = ["amount"]
            result["clarification_question"] = "How much was paid?"
        return result

    # Create / Update / Delete customer & supplier
    phone_match = re.search(r"\b(\d{10})\b", normalized)
    explicit_customer = explicit_new_customer_name(raw)
    if explicit_customer or any(phrase in normalized for phrase in ("add customer", "new customer", "add a customer", "create customer")):
        name = re.search(
            r"(?:add(?: a)?|new|create)\s+customer\s+(?:named\s+|called\s+)?([a-z][a-z .'-]{1,40}?)(?:\s+(?:phone|mobile|number|opening|balance|\d)|$)",
            normalized,
        )
        result["intent"] = "CREATE_CUSTOMER"
        result["customer_name"] = name.group(1).strip().title() if name else explicit_customer
        if phone_match:
            result["phone"] = phone_match.group(1)
        return result
    if any(phrase in normalized for phrase in ("add supplier", "new supplier", "add a supplier", "create supplier")):
        name = re.search(
            r"(?:add(?: a)?|new|create)\s+supplier\s+(?:named\s+|called\s+)?([a-z][a-z .&'-]{1,40}?)(?:\s+(?:phone|mobile|number|opening|balance|\d)|$)",
            normalized,
        )
        result["intent"] = "CREATE_SUPPLIER"
        result["supplier_name"] = name.group(1).strip().title() if name else None
        if phone_match:
            result["phone"] = phone_match.group(1)
        return result
    if any(phrase in normalized for phrase in ("delete customer", "remove customer")) and _known_party(normalized, customers):
        result["intent"] = "DELETE_CUSTOMER"
        result["customer_name"] = _known_party(normalized, customers)
        return result
    if any(phrase in normalized for phrase in ("delete supplier", "remove supplier")) and _known_party(normalized, suppliers):
        result["intent"] = "DELETE_SUPPLIER"
        result["supplier_name"] = _known_party(normalized, suppliers)
        return result
    if any(phrase in normalized for phrase in ("update customer", "edit customer", "change customer")) or (
        _known_party(normalized, customers) and "phone" in normalized
    ):
        result["intent"] = "UPDATE_CUSTOMER"
        result["customer_name"] = _known_party(normalized, customers)
        if phone_match:
            result["phone"] = phone_match.group(1)
        return result
    if any(phrase in normalized for phrase in ("update supplier", "edit supplier", "change supplier")) or (
        _known_party(normalized, suppliers) and "phone" in normalized
    ):
        result["intent"] = "UPDATE_SUPPLIER"
        result["supplier_name"] = _known_party(normalized, suppliers)
        if phone_match:
            result["phone"] = phone_match.group(1)
        return result

    # Create / Update / Delete product
    if any(phrase in normalized for phrase in ("add product", "new product", "add a product", "create product", "add item", "new item")):
        name_match = re.search(
            r"(?:add(?: a)?|new|create)\s+(?:product|item)\s+(?:named\s+|called\s+)?([a-z][a-z0-9 .'-]{1,40}?)(?:\s+(?:at|for|price|rs|rupees|\d)|$)",
            normalized,
        )
        price_match = re.search(r"(?:at|for|price|rs)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:rs|rupees?)", normalized)
        stock_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:kg|kilo|g|gm|l|ltr|litre|ml|packet|packets|piece|pieces|pcs|bag|bags|bottle|bottles|box|boxes|unit|units)\b", normalized)
        result["intent"] = "CREATE_PRODUCT"
        result["product_name"] = name_match.group(1).strip().title() if name_match else None
        if price_match:
            val = price_match.group(1) or price_match.group(2)
            result["selling_price_paise"] = int(rupees_to_paise(Decimal(val)))
        if stock_match:
            result["opening_stock"] = float(stock_match.group(1))
            unit = _unit_after(normalized, stock_match.start(1) + len(stock_match.group(1)), 15)
            if unit:
                result["unit"] = unit
        return result
    if mentions and any(phrase in normalized for phrase in ("delete product", "remove product", "deactivate product", "remove item", "delete item")):
        result["intent"] = "DELETE_PRODUCT"
        result["product_name"] = mentions[0]["product"].name
        return result
    if mentions and any(word in normalized for word in ("update", "change", "set")) and any(word in normalized for word in ("price", "rate", "cost", "reorder")):
        result["intent"] = "UPDATE_PRODUCT"
        result["product_name"] = mentions[0]["product"].name
        num = re.search(r"(?:to|at|is|=)\s*(?:rs\s*)?(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:rs|rupees?)", normalized)
        if num:
            val = num.group(1) or num.group(2)
            if "cost" in normalized:
                result["cost_price_paise"] = int(rupees_to_paise(Decimal(val)))
            elif "reorder" in normalized:
                result["reorder_level"] = float(val)
            else:
                result["selling_price_paise"] = int(rupees_to_paise(Decimal(val)))
        return result

    # Stock adjustment. The product name often sits between the verb and the
    # word "stock" ("adjust sugar stock"), so the trigger is a regex rather
    # than a fixed phrase.
    adjustment_trigger = re.search(
        r"\b(adjust|adjustment|correct(?:ion)?|reduce|decrease|remove|increase|add|found|shrink|loss)\b"
        r".*\b(stock|quantity|count)\b|\b(damaged|damage|wastage|expired|spoiled|moldy)\b",
        normalized,
    )
    if adjustment_trigger:
        change = _number_at(normalized, 0, len(normalized))
        result["intent"] = "ADJUST_STOCK"
        result["items"] = [{"product_name": mention["product"].name} for mention in mentions]
        if change is not None:
            magnitude = float(change[0])
            increase = any(
                word in normalized
                for word in ("increase", "add ", "found", "received more", "gain")
            )
            decrease = any(
                word in normalized
                for word in (
                    "reduce", "decrease", "remove", "shrink", "lost", "loss",
                    "damaged", "damage", "wastage", "expired", "spoiled",
                )
            )
            # "damage" and "wastage" are losses; otherwise the verb decides.
            if decrease or not increase:
                magnitude = -magnitude
            result["adjustment_quantity"] = magnitude
        else:
            result["adjustment_quantity"] = None
        result["reason"] = (
            "Damaged / wastage"
            if any(word in normalized for word in ("damag", "wast", "expired", "spoiled", "moldy"))
            else "Stock adjustment"
        )
        if not mentions:
            result["missing_fields"].append("product")
        if change is None:
            result["missing_fields"].append("quantity")
        if result["missing_fields"]:
            result["clarification_question"] = "Which product and how many units should be adjusted?"
        return result

    # Purchase
    purchase_words = ("bought", "purchase", "purchased", "added", "received stock", "stock aaya", "வாங்கின", "खरीद", "కొన్న")
    is_purchase = any(word in normalized for word in purchase_words)
    # Sale
    sale_words = ("sold", "sell", "sale", "gave", "given", "vitt", "விற்ற", "बेच", "बेचा", "दिया", "अम्मा", "అమ్మ", "kudutha", "diya")
    is_sale = (not is_purchase) and (
        any(word in normalized for word in sale_words)
        or bool(re.search(r"(?<!\w)दी(?!\w)", normalized))
    )
    if mentions and not is_purchase and not is_sale:
        if any(word in normalized for word in ("credit", "udhaar", "udhar", "kadan", "கடன", "கடன்", "उधार", "అప్పు", "-ku", " ko ")):
            is_sale = True
        elif "from " in normalized:
            is_purchase = True

    if is_purchase or is_sale:
        intent_type = "CREATE_PURCHASE" if is_purchase else "CREATE_SALE"
        default_method = "unpaid" if is_purchase else "cash"
        payment = _payment_method(normalized, default_method)
        items: list[dict[str, Any]] = []
        occupied_prices: list[tuple[int, int]] = []
        # Find price phrases first, bounded by the next product mention.
        for index, mention in enumerate(mentions):
            boundary = mentions[index + 1]["start"] if index + 1 < len(mentions) else len(normalized)
            price, price_start, price_end = _price_after(normalized, mention["end"], boundary)
            mention["price_paise"] = price
            if price is not None:
                occupied_prices.append((price_start, price_end))

        for index, mention in enumerate(mentions):
            previous_end = mentions[index - 1]["end"] if index > 0 else 0
            quantity_info = _number_at(normalized, max(previous_end, mention["start"] - 45), mention["start"])
            if quantity_info and any(
                quantity_info[1] < p_end and quantity_info[2] > p_start for p_start, p_end in occupied_prices
            ):
                quantity_info = None
            quantity = quantity_info[0] if quantity_info else None
            unit = None
            if quantity_info:
                unit = _unit_after(normalized, quantity_info[2], 20)
            if quantity is None:
                boundary = mentions[index + 1]["start"] if index + 1 < len(mentions) else min(len(normalized), mention["end"] + 40)
                after = normalized[mention["end"] : boundary]
                number = re.search(r"(\d+(?:\.\d+)?)", after)
                if number:
                    quantity = Decimal(number.group(1))
                    unit = _unit_after(normalized, mention["end"] + number.end(), 20)
            if unit is None:
                unit = _unit_after(normalized, mention["end"], 20)
            items.append(
                {
                    "product_name": mention["product"].name,
                    "quantity": float(quantity) if quantity is not None else None,
                    "unit": unit or mention["product"].unit,
                    "unit_price_paise": mention.get("price_paise"),
                }
            )

        result["intent"] = intent_type
        result["items"] = items
        result["payment_method"] = payment
        result["amount_paid_paise"] = _amount_paid(normalized)
        if is_sale:
            result["customer_name"] = _unknown_party(normalized, "customer") or _known_party(normalized, customers)
        if is_purchase:
            result["supplier_name"] = _known_party(normalized, suppliers) or _unknown_party(normalized, "supplier")
        if not items:
            unknown = _unknown_product_candidate(normalized)
            if unknown:
                result["missing_fields"].append(f"product:{unknown}")
                result["clarification_question"] = (
                    f"I could not find “{unknown}” in your shop. Which product did you mean?"
                )
            else:
                result["missing_fields"].append("items")
                result["clarification_question"] = "Which product and quantity did you mean?"
        for item in items:
            if item["quantity"] is None:
                result["missing_fields"].append(f"quantity:{item['product_name']}")
        if payment == "credit" and not result["customer_name"]:
            result["missing_fields"].append("customer")
        if is_purchase and payment == "unpaid" and not result["supplier_name"]:
            result["missing_fields"].append("supplier")
        if result["missing_fields"] and not result["clarification_question"]:
            first = result["missing_fields"][0]
            if first.startswith("quantity:"):
                result["clarification_question"] = f"How many {first.split(':', 1)[1]} did you mean?"
            elif first == "customer":
                result["clarification_question"] = "Which customer should I add this credit to?"
            elif first == "supplier":
                result["clarification_question"] = "Which supplier is this purchase from?"
            else:
                result["clarification_question"] = "I need one more detail to prepare this transaction."
        return result

    result["clarification_question"] = (
        "I could not identify a shop operation. Try: “Sold 2 kg sugar to Ramesh on credit” or open manual entry."
    )
    return result
