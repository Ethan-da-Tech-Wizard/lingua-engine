"""
Deterministic Grammar Validation & Repair Engine for lingua-engine.

Evaluates sentences against declarative language packs (packs/<lang>/laws.json),
declares VALID or GRAMMATICALLY_INCORRECT, cites exact Law IDs with explanations
localized to ui_lang (en, hi, hi-Latn, ...), and produces a deterministic repair.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from lingua_engine.pack_loader import LanguagePack, PackRegistry
from lingua_engine.translit import devanagari_to_roman, has_devanagari, roman_to_devanagari


@dataclass
class Violation:
    law_id: str
    severity: str
    found: str
    expected: str
    title: str
    explanation: str
    repair_note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "lawId": self.law_id,
            "severity": self.severity,
            "found": self.found,
            "expected": self.expected,
            "title": self.title,
            "explanation": self.explanation,
            "repairNote": self.repair_note,
        }


@dataclass
class ValidationResult:
    status: str  # "VALID" | "GRAMMATICALLY_INCORRECT" | "UNPARSEABLE"
    lang: str
    ui_lang: str
    input_text: str
    normalized_input: str
    corrected: str
    corrected_translit: str = ""
    violations: list[Violation] = field(default_factory=list)
    diffs: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "lang": self.lang,
            "ui_lang": self.ui_lang,
            "input": self.input_text,
            "normalized_input": self.normalized_input,
            "corrected": self.corrected,
            "corrected_translit": self.corrected_translit,
            "violations": [v.to_dict() for v in self.violations],
            "diffs": self.diffs,
        }


class DeterministicGrammarEngine:
    """Language-agnostic orchestrator dispatching deterministic validators per pack."""

    def __init__(self, registry: PackRegistry) -> None:
        self.registry = registry

    def _localize_law(
        self,
        pack: LanguagePack,
        law_id: str,
        ui_lang: str,
        vars_map: dict[str, str],
    ) -> tuple[str, str, str]:
        law = pack.law_by_id(law_id)
        if not law:
            return (law_id, "", "")
        i18n = law.get("i18n") or {}
        loc = i18n.get(ui_lang) or i18n.get(ui_lang.split("-")[0]) or i18n.get("en") or next(iter(i18n.values()), {})
        title = loc.get("title", law_id)
        explanation = loc.get("explanation", "")
        repair_tpl = loc.get("repairTemplate", "Replaced '{{found}}' with '{{expected}}'.")
        for k, v in vars_map.items():
            repair_tpl = repair_tpl.replace(f"{{{{{k}}}}}", v)
        return title, explanation, repair_tpl

    def validate(self, text: str, lang: str, ui_lang: str = "en") -> ValidationResult:
        pack = self.registry.get_language(lang)
        if not pack:
            return ValidationResult(
                status="UNPARSEABLE",
                lang=lang,
                ui_lang=ui_lang,
                input_text=text,
                normalized_input=text,
                corrected=text,
            )

        clean = unicodedata.normalize("NFC", text).strip()
        if not clean:
            return ValidationResult(
                status="UNPARSEABLE",
                lang=lang,
                ui_lang=ui_lang,
                input_text=text,
                normalized_input="",
                corrected="",
            )

        if lang == "hi":
            return self._validate_hindi(clean, pack, ui_lang)
        if lang == "en":
            return self._validate_english(clean, pack, ui_lang)

        # Fallback for future packs without specialized Python hooks yet
        return ValidationResult(
            status="VALID",
            lang=lang,
            ui_lang=ui_lang,
            input_text=text,
            normalized_input=clean,
            corrected=clean,
        )

    # ------------------------------------------------------------------
    # HINDI DETERMINISTIC ENGINE (Phases 1 -> 4)
    # ------------------------------------------------------------------
    def _validate_hindi(self, text: str, pack: LanguagePack, ui_lang: str) -> ValidationResult:
        # Allow Hinglish typing into the Hindi validator by transliterating first
        norm = roman_to_devanagari(text) if (not has_devanagari(text) and any(c.isalpha() for c in text)) else text
        trailing_punct = ""
        m_punct = re.search(r"([।?!.]+)$", norm)
        if m_punct:
            trailing_punct = m_punct.group(1)
            norm_body = norm[: m_punct.start()].strip()
        else:
            norm_body = norm

        tokens = norm_body.split()
        if not tokens:
            return ValidationResult("UNPARSEABLE", "hi", ui_lang, text, norm, norm)

        lex_by_lemma = {item["lemma"]: item for item in pack.lexicon}
        fusions = {(f["leftLemma"], f["rightLemma"]): f["surface"] for f in pack.morphology.get("fusions", [])}
        copula_paradigm = (pack.morphology.get("paradigms") or {}).get("copula_present", {})
        copula_forms = set(copula_paradigm.values())
        postpositions = {"को", "ने", "में", "पर", "से", "का", "की", "के"}

        violations: list[Violation] = []
        diffs: list[dict[str, str]] = []

        # PHASE 1A: HI-CASE-001 — Pronoun + Postposition Fusion (मैं + को -> मुझे, वह + ने -> उसने)
        new_tokens: list[str] = []
        i = 0
        while i < len(tokens):
            if i + 1 < len(tokens) and (tokens[i], tokens[i + 1]) in fusions:
                found = f"{tokens[i]} {tokens[i + 1]}"
                expected = fusions[(tokens[i], tokens[i + 1])]
                title, exp, rep = self._localize_law(pack, "HI-CASE-001", ui_lang, {"found": found, "expected": expected})
                violations.append(Violation("HI-CASE-001", "error", found, expected, title, exp, rep))
                diffs.append({"op": "fuse", "from": found, "to": expected, "lawId": "HI-CASE-001"})
                new_tokens.append(expected)
                i += 2
            else:
                new_tokens.append(tokens[i])
                i += 1
        tokens = new_tokens

        # PHASE 1B: HI-CASE-002 — Oblique Case for m_aa_stem nouns before postposition (लड़का को -> लड़के को)
        for idx in range(len(tokens) - 1):
            tok, nxt = tokens[idx], tokens[idx + 1]
            lex = lex_by_lemma.get(tok)
            if lex and lex.get("pos") == "NOUN" and (lex.get("features") or {}).get("declension") == "m_aa_stem":
                if nxt in postpositions and tok.endswith("ा"):
                    expected = tok[:-1] + "े"
                    title, exp, rep = self._localize_law(pack, "HI-CASE-002", ui_lang, {"found": tok, "expected": expected})
                    violations.append(Violation("HI-CASE-002", "error", tok, expected, title, exp, rep))
                    diffs.append({"op": "replace", "from": tok, "to": expected, "lawId": "HI-CASE-002"})
                    tokens[idx] = expected

        # Helper to identify habitual participle tokens (ending in ता/ती/ते with known verb stem)
        verb_stems = {
            (item.get("features") or {}).get("stem"): item
            for item in pack.lexicon
            if item.get("pos") == "VERB" and (item.get("features") or {}).get("stem")
        }

        def find_participle(tok: str) -> tuple[str, str] | None:
            for suf in ("ता", "ती", "ते"):
                if tok.endswith(suf) and len(tok) > len(suf):
                    stem = tok[: -len(suf)]
                    if stem in verb_stems:
                        return stem, suf
            return None

        # Identify subject features (first direct pronoun or noun)
        subj_tok = None
        subj_feats: dict[str, str] = {}
        subj_idx = -1
        for idx, tok in enumerate(tokens):
            if tok == "क्या" and idx == 0:
                continue
            lex = lex_by_lemma.get(tok)
            if lex and lex.get("pos") in ("PRON", "NOUN"):
                subj_tok = tok
                subj_feats = dict(lex.get("features") or {})
                subj_idx = idx
                break

        # PHASE 2: HI-NEG-001 — Negation 'नहीं' placement directly before main verb
        if "नहीं" in tokens:
            neg_idx = tokens.index("नहीं")
            verb_idx = next((idx for idx, t in enumerate(tokens) if find_participle(t) is not None), -1)
            if verb_idx != -1 and neg_idx != verb_idx - 1:
                found = " ".join(tokens)
                tokens.pop(neg_idx)
                verb_idx = next((idx for idx, t in enumerate(tokens) if find_participle(t) is not None), len(tokens))
                tokens.insert(verb_idx, "नहीं")
                expected = " ".join(tokens)
                title, exp, rep = self._localize_law(pack, "HI-NEG-001", ui_lang, {"found": found, "expected": expected})
                violations.append(Violation("HI-NEG-001", "error", found, expected, title, exp, rep))
                diffs.append({"op": "reorder", "from": found, "to": expected, "lawId": "HI-NEG-001"})

        # PHASE 3A: HI-AGR-001 — Present Copula 'होना' Agreement
        if subj_tok and subj_feats.get("case") != "dative":
            p = subj_feats.get("person", "3")
            num = subj_feats.get("number", "sg")
            hon = subj_feats.get("honorific", "")
            key = f"{p}.{num}.{hon}" if hon else f"{p}.{num}"
            expected_cop = copula_paradigm.get(key) or copula_paradigm.get(f"{p}.{num}")
            if expected_cop:
                for idx, tok in enumerate(tokens):
                    if tok in copula_forms and tok != expected_cop:
                        title, exp, rep = self._localize_law(
                            pack,
                            "HI-AGR-001",
                            ui_lang,
                            {"found": tok, "expected": expected_cop, "subject": subj_tok},
                        )
                        violations.append(Violation("HI-AGR-001", "error", tok, expected_cop, title, exp, rep))
                        diffs.append({"op": "replace", "from": tok, "to": expected_cop, "lawId": "HI-AGR-001"})
                        tokens[idx] = expected_cop

        # PHASE 3B: HI-AGR-002 — Habitual Participle (-ता / -ती / -ते) Gender/Number Agreement
        if subj_tok and subj_feats.get("case") != "dative":
            gender = subj_feats.get("gender", "m")
            num = subj_feats.get("number", "sg")
            hon = subj_feats.get("honorific", "")
            if gender == "f":
                expected_suf = "ती"
            elif num == "pl" or hon in ("familiar", "formal"):
                expected_suf = "ते"
            else:
                expected_suf = "ता"

            for idx, tok in enumerate(tokens):
                part = find_participle(tok)
                if part:
                    stem, found_suf = part
                    if found_suf != expected_suf:
                        expected_verb = stem + expected_suf
                        title, exp, rep = self._localize_law(
                            pack,
                            "HI-AGR-002",
                            ui_lang,
                            {"found": tok, "expected": expected_verb, "subject": subj_tok},
                        )
                        violations.append(Violation("HI-AGR-002", "error", tok, expected_verb, title, exp, rep))
                        diffs.append({"op": "replace", "from": tok, "to": expected_verb, "lawId": "HI-AGR-002"})
                        tokens[idx] = expected_verb

        # PHASE 4: HI-ORD-001 — Hindi SOV Word Order (Verb + Aux must be clause-final)
        verb_indices = [idx for idx, t in enumerate(tokens) if find_participle(t) is not None or t == "चाहिए"]
        cop_indices = [idx for idx, t in enumerate(tokens) if t in copula_forms]
        if verb_indices:
            v_idx = verb_indices[0]
            tail_start = v_idx
            # Check if there are non-verb/non-copula/non-neg tokens AFTER the verb/copula complex
            after_verb = [
                (idx, t)
                for idx, t in enumerate(tokens)
                if idx > v_idx and t not in copula_forms and t != "नहीं"
            ]
            if after_verb:
                found = " ".join(tokens)
                prefix = tokens[: (subj_idx + 1)] if subj_idx != -1 and subj_idx < v_idx else []
                middle_before = [
                    t for idx, t in enumerate(tokens)
                    if idx > subj_idx and idx < v_idx and t != "नहीं"
                ]
                moved_objs = [t for _, t in after_verb]
                neg_part = ["नहीं"] if "नहीं" in tokens else []
                verb_part = [tokens[v_idx]]
                cop_part = [tokens[idx] for idx in cop_indices]
                tokens = prefix + middle_before + moved_objs + neg_part + verb_part + cop_part
                expected = " ".join(tokens)
                title, exp, rep = self._localize_law(pack, "HI-ORD-001", ui_lang, {"found": found, "expected": expected})
                violations.append(Violation("HI-ORD-001", "error", found, expected, title, exp, rep))
                diffs.append({"op": "reorder", "from": found, "to": expected, "lawId": "HI-ORD-001"})

        corrected = " ".join(tokens) + trailing_punct
        status = "VALID" if not violations else "GRAMMATICALLY_INCORRECT"
        return ValidationResult(
            status=status,
            lang="hi",
            ui_lang=ui_lang,
            input_text=text,
            normalized_input=norm,
            corrected=corrected,
            corrected_translit=devanagari_to_roman(corrected),
            violations=violations,
            diffs=diffs,
        )

    # ------------------------------------------------------------------
    # ENGLISH DETERMINISTIC ENGINE (Phases 1 -> 4)
    # ------------------------------------------------------------------
    def _validate_english(self, text: str, pack: LanguagePack, ui_lang: str) -> ValidationResult:
        trailing_punct = ""
        m_punct = re.search(r"([?!.]+)$", text)
        if m_punct:
            trailing_punct = m_punct.group(1)
            body = text[: m_punct.start()].strip()
        else:
            body = text

        tokens = body.split()
        if not tokens:
            return ValidationResult("UNPARSEABLE", "en", ui_lang, text, text, text)

        paradigms = pack.morphology.get("paradigms") or {}
        be_present = paradigms.get("be_present", {})
        pron_to_nom = paradigms.get("pronoun_to_nom", {})
        pron_to_acc = paradigms.get("pronoun_to_acc", {})
        npi_to_any = paradigms.get("npi_to_any", {})
        vowel_exc = set(pack.morphology.get("vowel_onset_exceptions", []))
        cons_exc = set(pack.morphology.get("consonant_onset_exceptions", []))

        verbs_by_base: dict[str, dict[str, Any]] = {}
        verbs_by_3sg: dict[str, dict[str, Any]] = {}
        verbs_by_past: dict[str, dict[str, Any]] = {}
        for item in pack.lexicon:
            if item.get("pos") == "VERB":
                base = item["lemma"].lower()
                f = item.get("features") or {}
                verbs_by_base[base] = item
                if f.get("3sg"):
                    verbs_by_3sg[f["3sg"].lower()] = item
                if f.get("past"):
                    verbs_by_past[f["past"].lower()] = item

        violations: list[Violation] = []
        diffs: list[dict[str, str]] = []

        def preserve_case(orig: str, repl: str) -> str:
            if orig.isupper() and len(orig) > 1:
                return repl.upper()
            if orig and orig[0].isupper():
                return repl[0].upper() + repl[1:]
            return repl

        # PHASE 1A: EN-CASE-001 — Subject vs Object Pronoun Case
        first_low = tokens[0].lower()
        if first_low in pron_to_nom:
            expected = preserve_case(tokens[0], pron_to_nom[first_low])
            title, exp, rep = self._localize_law(pack, "EN-CASE-001", ui_lang, {"found": tokens[0], "expected": expected})
            violations.append(Violation("EN-CASE-001", "error", tokens[0], expected, title, exp, rep))
            diffs.append({"op": "replace", "from": tokens[0], "to": expected, "lawId": "EN-CASE-001"})
            tokens[0] = expected

        for idx in range(1, len(tokens)):
            low = tokens[idx].lower()
            prev_low = tokens[idx - 1].lower()
            # Nominative pronoun appearing in object position after verb/preposition
            if low in pron_to_acc and (
                prev_low in verbs_by_base
                or prev_low in verbs_by_3sg
                or prev_low in verbs_by_past
                or prev_low in {"to", "for", "with", "at", "from", "by", "about"}
            ):
                expected = pron_to_acc[low]
                title, exp, rep = self._localize_law(pack, "EN-CASE-001", ui_lang, {"found": tokens[idx], "expected": expected})
                violations.append(Violation("EN-CASE-001", "error", tokens[idx], expected, title, exp, rep))
                diffs.append({"op": "replace", "from": tokens[idx], "to": expected, "lawId": "EN-CASE-001"})
                tokens[idx] = expected

        # PHASE 1B: EN-ART-001 — Indefinite article 'a' vs 'an'
        for idx in range(len(tokens) - 1):
            low = tokens[idx].lower()
            if low in ("a", "an"):
                nxt = tokens[idx + 1]
                nxt_low = re.sub(r"[^a-z]", "", nxt.lower())
                if not nxt_low:
                    continue
                if nxt_low in vowel_exc:
                    is_vowel_sound = True
                elif nxt_low in cons_exc:
                    is_vowel_sound = False
                else:
                    is_vowel_sound = nxt_low[0] in "aeiou"
                expected_art = "an" if is_vowel_sound else "a"
                if low != expected_art:
                    repl = preserve_case(tokens[idx], expected_art)
                    title, exp, rep = self._localize_law(
                        pack, "EN-ART-001", ui_lang, {"found": tokens[idx], "expected": repl, "next_word": nxt}
                    )
                    violations.append(Violation("EN-ART-001", "error", tokens[idx], repl, title, exp, rep))
                    diffs.append({"op": "replace", "from": tokens[idx], "to": repl, "lawId": "EN-ART-001"})
                    tokens[idx] = repl

        # Determine Subject person/number
        subj = tokens[0].lower()
        subj_key = "3.sg"
        if subj == "i":
            subj_key = "1.sg"
        elif subj == "you":
            subj_key = "2.pl"
        elif subj == "we":
            subj_key = "1.pl"
        elif subj == "they":
            subj_key = "3.pl"
        elif subj in ("he", "she", "it"):
            subj_key = "3.sg"

        # PHASE 2A: EN-AUX-001 — do/does/did agreement & bare infinitive
        do_aux_set = {"do", "does", "did", "don't", "doesn't", "didn't"}
        for idx, tok in enumerate(tokens):
            low = tok.lower()
            if low in do_aux_set:
                neg = "n't" in low
                is_past = low.startswith("did")
                if not is_past:
                    expected_aux = ("doesn't" if neg else "does") if subj_key == "3.sg" else ("don't" if neg else "do")
                    if low != expected_aux:
                        repl = preserve_case(tok, expected_aux)
                        title, exp, rep = self._localize_law(
                            pack, "EN-AUX-001", ui_lang, {"found": tok, "expected": repl}
                        )
                        violations.append(Violation("EN-AUX-001", "error", tok, repl, title, exp, rep))
                        diffs.append({"op": "replace", "from": tok, "to": repl, "lawId": "EN-AUX-001"})
                        tokens[idx] = repl

                # Next content verb must be base form
                for v_idx in range(idx + 1, min(idx + 3, len(tokens))):
                    v_low = tokens[v_idx].lower()
                    if v_low == "not":
                        continue
                    base_item = verbs_by_3sg.get(v_low) or verbs_by_past.get(v_low)
                    if base_item and v_low != base_item["lemma"].lower():
                        expected_v = base_item["lemma"].lower()
                        title, exp, rep = self._localize_law(
                            pack, "EN-AUX-001", ui_lang, {"found": tokens[v_idx], "expected": expected_v}
                        )
                        violations.append(Violation("EN-AUX-001", "error", tokens[v_idx], expected_v, title, exp, rep))
                        diffs.append({"op": "replace", "from": tokens[v_idx], "to": expected_v, "lawId": "EN-AUX-001"})
                        tokens[v_idx] = expected_v
                    break

        # PHASE 2B: EN-NEG-001 — No Double Negation
        neg_seen = False
        for idx, tok in enumerate(tokens):
            low = tok.lower()
            if low in {"not", "never", "don't", "doesn't", "didn't", "isn't", "aren't", "wasn't", "weren't", "can't"}:
                neg_seen = True
            elif neg_seen and low in npi_to_any:
                expected = npi_to_any[low]
                title, exp, rep = self._localize_law(pack, "EN-NEG-001", ui_lang, {"found": tok, "expected": expected})
                violations.append(Violation("EN-NEG-001", "error", tok, expected, title, exp, rep))
                diffs.append({"op": "replace", "from": tok, "to": expected, "lawId": "EN-NEG-001"})
                tokens[idx] = expected

        # PHASE 3A: EN-AGR-001 — Copula 'be' (am / is / are)
        if len(tokens) >= 2 and tokens[1].lower() in {"am", "is", "are"}:
            expected_be = be_present.get(subj_key, "is")
            if tokens[1].lower() != expected_be:
                title, exp, rep = self._localize_law(
                    pack, "EN-AGR-001", ui_lang, {"found": tokens[1], "expected": expected_be, "subject": tokens[0]}
                )
                violations.append(Violation("EN-AGR-001", "error", tokens[1], expected_be, title, exp, rep))
                diffs.append({"op": "replace", "from": tokens[1], "to": expected_be, "lawId": "EN-AGR-001"})
                tokens[1] = expected_be

        # PHASE 3B: EN-AGR-002 — Present simple 3rd-person singular (-s)
        has_aux = any(t.lower() in do_aux_set or t.lower() in {"am", "is", "are", "will", "can"} for t in tokens)
        if not has_aux and len(tokens) >= 2:
            v_low = tokens[1].lower()
            if subj_key == "3.sg" and v_low in verbs_by_base:
                expected_v = (verbs_by_base[v_low].get("features") or {}).get("3sg", v_low + "s")
                title, exp, rep = self._localize_law(
                    pack, "EN-AGR-002", ui_lang, {"found": tokens[1], "expected": expected_v, "subject": tokens[0]}
                )
                violations.append(Violation("EN-AGR-002", "error", tokens[1], expected_v, title, exp, rep))
                diffs.append({"op": "replace", "from": tokens[1], "to": expected_v, "lawId": "EN-AGR-002"})
                tokens[1] = expected_v
            elif subj_key != "3.sg" and v_low in verbs_by_3sg:
                expected_v = verbs_by_3sg[v_low]["lemma"].lower()
                title, exp, rep = self._localize_law(
                    pack, "EN-AGR-002", ui_lang, {"found": tokens[1], "expected": expected_v, "subject": tokens[0]}
                )
                violations.append(Violation("EN-AGR-002", "error", tokens[1], expected_v, title, exp, rep))
                diffs.append({"op": "replace", "from": tokens[1], "to": expected_v, "lawId": "EN-AGR-002"})
                tokens[1] = expected_v

        # PHASE 4: EN-ORD-001 — SVO Word Order (detect SOV input like "I an apple eat")
        if len(tokens) >= 3 and not has_aux:
            last_low = tokens[-1].lower()
            second_low = tokens[1].lower()
            if (last_low in verbs_by_base or last_low in verbs_by_3sg) and (
                second_low not in verbs_by_base and second_low not in verbs_by_3sg
            ):
                found = " ".join(tokens)
                verb_tok = tokens.pop(-1)
                # Ensure 3sg agreement on moved verb too
                if subj_key == "3.sg" and verb_tok.lower() in verbs_by_base:
                    verb_tok = (verbs_by_base[verb_tok.lower()].get("features") or {}).get("3sg", verb_tok + "s")
                elif subj_key != "3.sg" and verb_tok.lower() in verbs_by_3sg:
                    verb_tok = verbs_by_3sg[verb_tok.lower()]["lemma"].lower()
                tokens.insert(1, verb_tok)
                expected = " ".join(tokens)
                title, exp, rep = self._localize_law(pack, "EN-ORD-001", ui_lang, {"found": found, "expected": expected})
                violations.append(Violation("EN-ORD-001", "error", found, expected, title, exp, rep))
                diffs.append({"op": "reorder", "from": found, "to": expected, "lawId": "EN-ORD-001"})

        corrected = " ".join(tokens) + trailing_punct
        status = "VALID" if not violations else "GRAMMATICALLY_INCORRECT"
        return ValidationResult(
            status=status,
            lang="en",
            ui_lang=ui_lang,
            input_text=text,
            normalized_input=text,
            corrected=corrected,
            violations=violations,
            diffs=diffs,
        )
