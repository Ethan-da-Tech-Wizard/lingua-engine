"""
Offline-first translator for lingua-engine.

Uses open-source Argos Translate (MIT/CC0) when offline neural models are installed,
and enriches every translation with phonetic transliteration + word-by-word dictionary
glosses. Falls back gracefully to curated phrase + concept-pivot dictionary translation
so it ALWAYS works 100% offline.
"""

from __future__ import annotations

import re
from typing import Any

from lingua_engine.dictionary import DictionaryEngine
from lingua_engine.pack_loader import PackRegistry
from lingua_engine.translit import devanagari_to_roman, has_devanagari, roman_to_devanagari

# Curated high-frequency conversational phrase table (100% offline instant accuracy)
PHRASE_MAP_EN_HI: dict[str, str] = {
    "hello": "नमस्ते",
    "hi": "नमस्ते",
    "thank you": "धन्यवाद",
    "thanks": "धन्यवाद",
    "please": "कृपया",
    "i am fine": "मैं ठीक हूँ",
    "how are you": "आप कैसे हैं?",
    "what is your name": "आपका नाम क्या है?",
    "my name is": "मेरा नाम है",
    "i need water": "मुझे पानी चाहिए",
    "i need help": "मुझे मदद चाहिए",
    "where is the market": "बाज़ार कहाँ है?",
    "where is the bus stop": "बस स्टॉप कहाँ है?",
    "i am learning hindi": "मैं हिंदी सीख रहा हूँ",
    "i eat an apple": "मैं सेब खाता हूँ",
    "i drink tea": "मैं चाय पीता हूँ",
    "i do not understand": "मैं नहीं समझता हूँ",
    "see you again": "फिर मिलेंगे",
    "this is good": "यह अच्छा है",
    "are you ready": "क्या आप तैयार हैं?",
    "yes": "हाँ",
    "no": "नहीं",
}

PHRASE_MAP_HI_EN: dict[str, str] = {v.rstrip("?।"): k for k, v in PHRASE_MAP_EN_HI.items()}


class OfflineTranslator:
    """Fluid offline translator with Argos Translate + word-by-word glosses."""

    def __init__(self, registry: PackRegistry, dictionary: DictionaryEngine) -> None:
        self.registry = registry
        self.dictionary = dictionary
        self._argos_available = self._check_argos()

    def _check_argos(self) -> bool:
        try:
            import argostranslate.translate  # noqa: F401
            return True
        except ImportError:
            return False

    def engine_status(self) -> dict[str, Any]:
        pairs: list[str] = []
        if self._argos_available:
            try:
                import argostranslate.translate as at
                for lang in at.get_installed_languages():
                    for trans in lang.translations_from:
                        pairs.append(f"{lang.code}->{trans.to_lang.code}")
            except Exception:
                pass
        return {
            "argos_installed": self._argos_available,
            "neural_pairs": pairs,
            "offline_ready": True,
        }

    def _try_argos(self, text: str, src: str, tgt: str) -> str | None:
        if not self._argos_available:
            return None
        try:
            import argostranslate.translate as at
            installed = at.get_installed_languages()
            src_lang = next((l for l in installed if l.code == src), None)
            tgt_lang = next((l for l in installed if l.code == tgt), None)
            if src_lang and tgt_lang:
                trans = src_lang.get_translation(tgt_lang)
                if trans:
                    return trans.translate(text)
        except Exception:
            return None
        return None

    def _build_gloss(self, text: str, src: str, tgt: str) -> list[dict[str, str]]:
        tokens = re.findall(r"[\w\u0900-\u097F]+", text, flags=re.UNICODE)
        glosses: list[dict[str, str]] = []
        for tok in tokens[:24]:
            hits = self.dictionary.search(tok, limit=1)
            if hits:
                h = hits[0]
                if src == "hi":
                    meaning = h["glosses"].split(";")[0].strip()
                    glosses.append({
                        "token": tok,
                        "translit": devanagari_to_roman(tok) if has_devanagari(tok) else tok,
                        "meaning": meaning,
                        "pos": h.get("pos", ""),
                    })
                else:
                    glosses.append({
                        "token": tok,
                        "translit": h.get("translit", ""),
                        "meaning": h["headword"] if h["lang"] == tgt else h["glosses"].split(";")[0].strip(),
                        "pos": h.get("pos", ""),
                    })
            else:
                glosses.append({
                    "token": tok,
                    "translit": devanagari_to_roman(tok) if has_devanagari(tok) else "",
                    "meaning": "",
                    "pos": "",
                })
        return glosses

    def translate(self, text: str, src_lang: str, tgt_lang: str) -> dict[str, Any]:
        raw = text.strip()
        if not raw:
            return {
                "src_lang": src_lang,
                "tgt_lang": tgt_lang,
                "src_text": "",
                "tgt_text": "",
                "translit": "",
                "engine": "none",
                "gloss": [],
            }

        # Normalize Hinglish input when src_lang is hi
        norm_src = raw
        if src_lang == "hi" and not has_devanagari(raw) and any(c.isalpha() for c in raw):
            norm_src = roman_to_devanagari(raw)

        if src_lang == tgt_lang:
            return {
                "src_lang": src_lang,
                "tgt_lang": tgt_lang,
                "src_text": norm_src,
                "tgt_text": norm_src,
                "translit": devanagari_to_roman(norm_src) if has_devanagari(norm_src) else "",
                "engine": "identity",
                "gloss": self._build_gloss(norm_src, src_lang, tgt_lang),
            }

        # 1. Try offline neural Argos Translate first
        neural = self._try_argos(norm_src, src_lang, tgt_lang)
        if neural:
            return {
                "src_lang": src_lang,
                "tgt_lang": tgt_lang,
                "src_text": norm_src,
                "tgt_text": neural,
                "translit": devanagari_to_roman(neural) if has_devanagari(neural) else "",
                "engine": "argos_neural_offline",
                "gloss": self._build_gloss(norm_src, src_lang, tgt_lang),
            }

        # 2. High-accuracy curated offline phrase match
        key = re.sub(r"[?!.।]+$", "", norm_src.lower()).strip()
        if src_lang == "en" and tgt_lang == "hi" and key in PHRASE_MAP_EN_HI:
            out = PHRASE_MAP_EN_HI[key]
            return {
                "src_lang": src_lang,
                "tgt_lang": tgt_lang,
                "src_text": norm_src,
                "tgt_text": out,
                "translit": devanagari_to_roman(out),
                "engine": "offline_phrase_book",
                "gloss": self._build_gloss(out, "hi", "en"),
            }
        if src_lang == "hi" and tgt_lang == "en" and key in PHRASE_MAP_HI_EN:
            out = PHRASE_MAP_HI_EN[key].capitalize()
            return {
                "src_lang": src_lang,
                "tgt_lang": tgt_lang,
                "src_text": norm_src,
                "tgt_text": out,
                "translit": devanagari_to_roman(norm_src),
                "engine": "offline_phrase_book",
                "gloss": self._build_gloss(norm_src, "hi", "en"),
            }

        # 3. Offline dictionary token-by-token translation fallback
        tokens = re.findall(r"[\w\u0900-\u097F]+", norm_src, flags=re.UNICODE)
        translated_parts: list[str] = []
        for tok in tokens:
            hits = self.dictionary.search(tok, limit=1)
            if hits:
                h = hits[0]
                if tgt_lang == "hi":
                    translated_parts.append(h["headword"] if h["lang"] == "hi" else tok)
                else:
                    translated_parts.append(h["glosses"].split(";")[0].split(",")[0].strip() or tok)
            else:
                translated_parts.append(tok)

        out = " ".join(translated_parts)
        return {
            "src_lang": src_lang,
            "tgt_lang": tgt_lang,
            "src_text": norm_src,
            "tgt_text": out,
            "translit": devanagari_to_roman(out) if has_devanagari(out) else devanagari_to_roman(norm_src) if has_devanagari(norm_src) else "",
            "engine": "offline_dictionary_gloss",
            "gloss": self._build_gloss(norm_src, src_lang, tgt_lang),
        }
