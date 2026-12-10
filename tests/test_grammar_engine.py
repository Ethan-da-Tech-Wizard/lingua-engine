"""Deterministic Grammar Engine tests for Hindi (hi) and English (en) packs."""

from lingua_engine.grammar_engine import DeterministicGrammarEngine
from lingua_engine.pack_loader import PackRegistry

registry = PackRegistry()
engine = DeterministicGrammarEngine(registry)


def test_hindi_valid_sentence():
    res = engine.validate("मैं सेब खाता हूँ", lang="hi", ui_lang="en")
    assert res.status == "VALID"
    assert res.violations == []


def test_hindi_pronoun_postposition_fusion():
    res = engine.validate("मैं को पानी चाहिए", lang="hi", ui_lang="en")
    assert res.status == "GRAMMATICALLY_INCORRECT"
    assert any(v.law_id == "HI-CASE-001" for v in res.violations)
    assert res.corrected == "मुझे पानी चाहिए"
    assert engine.validate(res.corrected, lang="hi").status == "VALID"


def test_hindi_oblique_noun_before_postposition():
    res = engine.validate("लड़का को किताब दो", lang="hi", ui_lang="hi")
    assert res.status == "GRAMMATICALLY_INCORRECT"
    assert any(v.law_id == "HI-CASE-002" for v in res.violations)
    assert res.corrected == "लड़के को किताब दो"
    # Verify explanation is localized to Hindi Devanagari
    assert "तिर्यक" in res.violations[0].title


def test_hindi_copula_and_participle_agreement():
    res = engine.validate("लड़की किताब पढ़ता है", lang="hi", ui_lang="hi-Latn")
    assert res.status == "GRAMMATICALLY_INCORRECT"
    assert any(v.law_id == "HI-AGR-002" for v in res.violations)
    assert res.corrected == "लड़की किताब पढ़ती है"

    res2 = engine.validate("मैं छात्र है", lang="hi", ui_lang="en")
    assert res2.status == "GRAMMATICALLY_INCORRECT"
    assert any(v.law_id == "HI-AGR-001" for v in res2.violations)
    assert res2.corrected == "मैं छात्र हूँ"


def test_hindi_sov_word_order_and_negation():
    res = engine.validate("मैं खाता हूँ सेब", lang="hi", ui_lang="en")
    assert res.status == "GRAMMATICALLY_INCORRECT"
    assert any(v.law_id == "HI-ORD-001" for v in res.violations)
    assert res.corrected == "मैं सेब खाता हूँ"

    res_neg = engine.validate("मैं खाता नहीं हूँ", lang="hi", ui_lang="en")
    assert res_neg.status == "GRAMMATICALLY_INCORRECT"
    assert any(v.law_id == "HI-NEG-001" for v in res_neg.violations)
    assert res_neg.corrected == "मैं नहीं खाता हूँ"


def test_hindi_hinglish_input_validation():
    res = engine.validate("main chhatra hai", lang="hi", ui_lang="en")
    assert res.status == "GRAMMATICALLY_INCORRECT"
    assert res.corrected == "मैं छात्र हूँ"


def test_english_laws_and_bilingual_hindi_explanations():
    res = engine.validate("Me am happy", lang="en", ui_lang="hi")
    assert res.status == "GRAMMATICALLY_INCORRECT"
    assert any(v.law_id == "EN-CASE-001" for v in res.violations)
    assert res.corrected == "I am happy"
    assert "सर्वनाम" in res.violations[0].title

    res2 = engine.validate("He don't likes a apple", lang="en", ui_lang="en")
    assert res2.status == "GRAMMATICALLY_INCORRECT"
    ids = {v.law_id for v in res2.violations}
    assert {"EN-AUX-001", "EN-ART-001"}.issubset(ids)
    assert res2.corrected == "He doesn't like an apple"
    assert engine.validate(res2.corrected, lang="en").status == "VALID"

    res3 = engine.validate("I don't know nothing", lang="en", ui_lang="en")
    assert res3.corrected == "I don't know anything"

    res4 = engine.validate("I an apple eat", lang="en", ui_lang="en")
    assert res4.corrected == "I eat an apple"
