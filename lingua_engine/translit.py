"""
Deterministic, zero-dependency bidirectional Devanagari <-> Hinglish phonetic transliterator.

Supports:
- Hinglish / phonetic Romanized input -> Devanagari (for live phonetic typing & grammar checking)
- Devanagari -> readable Hinglish (for learners & offline chat)
"""

from __future__ import annotations

import re
import unicodedata

# High-frequency exact Hinglish overrides for natural, accurate everyday typing
HINGLISH_OVERRIDES: dict[str, str] = {
    "namaste": "नमस्ते",
    "namaskar": "नमस्कार",
    "dhanyavaad": "धन्यवाद",
    "dhanyawad": "धन्यवाद",
    "dhanyavad": "धन्यवाद",
    "shukriya": "शुक्रिया",
    "kripaya": "कृपया",
    "main": "मैं",
    "mein": "में",
    "hoon": "हूँ",
    "hun": "हूँ",
    "hai": "है",
    "hain": "हैं",
    "ho": "हो",
    "tum": "तुम",
    "aap": "आप",
    "aapka": "आपका",
    "apka": "आपका",
    "aapki": "आपकी",
    "aapke": "आपके",
    "hum": "हम",
    "yah": "यह",
    "yeh": "यह",
    "vah": "वह",
    "woh": "वह",
    "ve": "वे",
    "mujhe": "मुझे",
    "maine": "मैंने",
    "usne": "उसने",
    "use": "उसे",
    "tumhein": "तुम्हें",
    "paani": "पानी",
    "pani": "पानी",
    "chaay": "चाय",
    "chai": "चाय",
    "naam": "नाम",
    "theek": "ठीक",
    "thik": "ठीक",
    "achha": "अच्छा",
    "accha": "अच्छा",
    "khush": "खुश",
    "taiyaar": "तैयार",
    "taiyar": "तैयार",
    "nahin": "नहीं",
    "nahi": "नहीं",
    "haan": "हाँ",
    "han": "हाँ",
    "kya": "क्या",
    "kahaan": "कहाँ",
    "kahan": "कहाँ",
    "kaise": "कैसे",
    "kaisa": "कैसा",
    "kaisi": "कैसी",
    "kaun": "कौन",
    "kyon": "क्यों",
    "kyun": "क्यों",
    "kab": "कब",
    "kitna": "कितना",
    "kitne": "कितने",
    "chahiye": "चाहिए",
    "chahie": "चाहिए",
    "madad": "मदद",
    "bazaar": "बाज़ार",
    "bazar": "बाज़ार",
    "chhatra": "छात्र",
    "chatra": "छात्र",
    "kitaab": "किताब",
    "kitab": "किताब",
    "ladka": "लड़का",
    "ladke": "लड़के",
    "ladki": "लड़की",
    "seb": "सेब",
    "ghar": "घर",
    "dost": "दोस्त",
    "hindi": "हिंदी",
    "kamra": "कमरा",
    "kamre": "कमरे",
    "khaata": "खाता",
    "khata": "खाता",
    "khaati": "खाती",
    "khaate": "खाते",
    "khaana": "खाना",
    "khana": "खाना",
    "peeta": "पीता",
    "pita": "पीता",
    "peeti": "पीती",
    "peete": "पीते",
    "padhta": "पढ़ता",
    "padhti": "पढ़ती",
    "padhte": "पढ़ते",
    "bolta": "बोलता",
    "bolti": "बोलती",
    "bolte": "बोलते",
    "seekhta": "सीखता",
    "seekhti": "सीखती",
    "seekhte": "सीखते",
    "raha": "रहा",
    "rahi": "रही",
    "rahe": "रहे",
    "tha": "था",
    "thi": "थी",
    "the": "थे",
    "kal": "कल",
    "aaj": "आज",
    "phir": "फिर",
    "milenge": "मिलेंगे",
    "jaaunga": "जाऊँगा",
    "jaunga": "जाऊँगा",
    "ko": "को",
    "ne": "ने",
    "par": "पर",
    "se": "से",
    "ka": "का",
    "ki": "की",
    "ke": "के",
    "do": "दो",
}

INDEP_VOWELS: list[tuple[str, str]] = [
    ("aa", "आ"), ("ii", "ई"), ("ee", "ई"), ("uu", "ऊ"), ("oo", "ऊ"),
    ("ai", "ऐ"), ("au", "औ"), ("ri", "ऋ"),
    ("a", "अ"), ("i", "इ"), ("u", "उ"), ("e", "ए"), ("o", "ओ"),
]

MATRAS: list[tuple[str, str]] = [
    ("aa", "ा"), ("ii", "ी"), ("ee", "ी"), ("uu", "ू"), ("oo", "ू"),
    ("ai", "ै"), ("au", "ौ"),
    ("a", ""), ("i", "ि"), ("u", "ु"), ("e", "े"), ("o", "ो"),
]

CONSONANTS: list[tuple[str, str]] = [
    ("ksh", "क्ष"), ("gya", "ज्ञ"), ("tr", "त्र"),
    ("chh", "छ"), ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"),
    ("th", "थ"), ("dh", "ध"), ("ph", "फ"), ("bh", "भ"), ("sh", "श"),
    ("k", "क"), ("g", "ग"), ("j", "ज"), ("t", "त"), ("d", "द"),
    ("n", "न"), ("p", "प"), ("f", "फ"), ("b", "ब"), ("m", "म"),
    ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"),
    ("s", "स"), ("h", "ह"), ("z", "ज़"), ("q", "क़"),
]

# Devanagari -> Roman mapping
DEVA_INDEP_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
}
DEVA_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
}
DEVA_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
    "ड़": "d", "ढ़": "dh", "ज़": "z", "फ़": "f", "क़": "q", "ख़": "kh", "ग़": "g",
}
DEVA_SIGNS = {
    "ं": "n",
    "ँ": "n",
    "ः": "h",
    "़": "",
    "।": ".",
}
HALANT = "्"


def has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in text)


def _roman_word_to_devanagari(word: str) -> str:
    low = word.lower()
    if low in HINGLISH_OVERRIDES:
        return HINGLISH_OVERRIDES[low]

    out: list[str] = []
    i = 0
    n = len(low)
    while i < n:
        # Try consonant first
        matched_cons = None
        for rom, deva in CONSONANTS:
            if low.startswith(rom, i):
                matched_cons = (rom, deva)
                break
        if matched_cons:
            rom, deva = matched_cons
            i += len(rom)
            # Check following vowel matra
            matched_matra = None
            for vrom, matra in MATRAS:
                if low.startswith(vrom, i):
                    matched_matra = (vrom, matra)
                    break
            if matched_matra:
                vrom, matra = matched_matra
                out.append(deva + matra)
                i += len(vrom)
            else:
                # Word-final consonant drops inherent schwa; medial before another consonant takes halant
                if i < n and low[i].isalpha():
                    out.append(deva + HALANT)
                else:
                    out.append(deva)
            continue

        # Try independent vowel
        matched_v = None
        for vrom, deva in INDEP_VOWELS:
            if low.startswith(vrom, i):
                matched_v = (vrom, deva)
                break
        if matched_v:
            vrom, deva = matched_v
            out.append(deva)
            i += len(vrom)
            continue

        out.append(word[i])
        i += 1
    return "".join(out)


def roman_to_devanagari(text: str) -> str:
    """Convert phonetic Romanized/Hinglish text to Devanagari."""
    text = unicodedata.normalize("NFC", text)
    parts = re.split(r"([A-Za-z]+)", text)
    result = []
    for part in parts:
        if part.isalpha() and part.isascii():
            result.append(_roman_word_to_devanagari(part))
        else:
            result.append(part)
    return "".join(result)


def devanagari_to_roman(text: str) -> str:
    """Convert Devanagari text to readable Hinglish transliteration."""
    text = unicodedata.normalize("NFC", text)
    # Build reverse overrides for cleanest learner-friendly output
    reverse_overrides = {
        "मैं": "main",
        "में": "mein",
        "हूँ": "hoon",
        "है": "hai",
        "हैं": "hain",
        "हो": "ho",
        "यह": "yah",
        "वह": "vah",
        "वे": "ve",
        "नहीं": "nahin",
        "कहाँ": "kahaan",
        "चाहिए": "chahiye",
        "मुझे": "mujhe",
        "नमस्ते": "namaste",
        "धन्यवाद": "dhanyavaad",
        "पानी": "paani",
        "चाय": "chaay",
        "ठीक": "theek",
        "अच्छा": "achha",
        "किताब": "kitaab",
        "लड़का": "ladka",
        "लड़के": "ladke",
        "लड़की": "ladki",
        "छात्र": "chhatra",
        "सेब": "seb",
        "बाज़ार": "bazaar",
        "क्या": "kya",
    }

    tokens = re.split(r"(\s+|[।.,?!]+)", text)
    out_tokens: list[str] = []
    for tok in tokens:
        if tok in reverse_overrides:
            out_tokens.append(reverse_overrides[tok])
            continue
        if not has_devanagari(tok):
            out_tokens.append("." if tok == "।" else tok)
            continue

        chars = list(tok)
        buf: list[str] = []
        i = 0
        while i < len(chars):
            ch = chars[i]
            # Handle nukta combined characters like क़, ज़, ड़
            if i + 1 < len(chars) and chars[i + 1] == "़":
                pair = ch + "़"
                if pair in DEVA_CONSONANTS:
                    ch = pair
                    i += 1
            if ch in DEVA_INDEP_VOWELS:
                buf.append(DEVA_INDEP_VOWELS[ch])
            elif ch in DEVA_CONSONANTS:
                base = DEVA_CONSONANTS[ch]
                nxt = chars[i + 1] if i + 1 < len(chars) else ""
                if nxt == HALANT:
                    buf.append(base)
                    i += 1
                elif nxt in DEVA_MATRAS:
                    buf.append(base + DEVA_MATRAS[nxt])
                    i += 1
                elif i == len(chars) - 1:
                    # Word-final schwa deletion in modern Hindi
                    buf.append(base)
                else:
                    buf.append(base + "a")
            elif ch in DEVA_SIGNS:
                buf.append(DEVA_SIGNS[ch])
            else:
                buf.append(ch)
            i += 1
        out_tokens.append("".join(buf))
    return "".join(out_tokens)
