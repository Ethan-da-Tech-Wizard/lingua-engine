"""Transliteration & SQLite FTS5 Dictionary tests."""

from lingua_engine.dictionary import DictionaryEngine
from lingua_engine.pack_loader import PackRegistry
from lingua_engine.translit import devanagari_to_roman, roman_to_devanagari

registry = PackRegistry()
dictionary = DictionaryEngine(registry)


def test_phonetic_transliteration_roundtrip():
    assert roman_to_devanagari("namaste") == "नमस्ते"
    assert roman_to_devanagari("mujhe paani chahiye") == "मुझे पानी चाहिए"
    assert roman_to_devanagari("main theek hoon") == "मैं ठीक हूँ"
    assert "namaste" in devanagari_to_roman("नमस्ते").lower()
    assert "paani" in devanagari_to_roman("पानी").lower()


def test_dictionary_bidirectional_fts5_search():
    stats = dictionary.stats()
    assert stats["indexed_entries"] >= 50

    # English -> Hindi
    hits_en = dictionary.search("water", limit=5)
    assert any(h["headword"] == "पानी" for h in hits_en)

    # Hinglish -> Hindi
    hits_rom = dictionary.search("paani", limit=5)
    assert any(h["headword"] == "पानी" for h in hits_rom)

    # Devanagari -> English
    hits_hi = dictionary.search("नमस्ते", limit=5)
    assert len(hits_hi) >= 1
    assert "hello" in hits_hi[0]["glosses"].lower() or "greetings" in hits_hi[0]["glosses"].lower()
