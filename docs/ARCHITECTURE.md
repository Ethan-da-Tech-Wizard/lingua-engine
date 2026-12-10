# Architecture — `lingua-engine`

## 1. Design Philosophy: Symmetric Multi-Language Core

`lingua-engine` is designed so **no language is hardcoded as the primary language**. Every runtime view is governed by three independent BCP-47 language pointers:

- `ui_lang`: Language/script for UI labels, grammar law explanations, and repair messages (e.g. `en`, `hi`, `hi-Latn`).
- `source_lang`: User's input/reference language.
- `target_lang`: Active learning, grammar-checking, or translation target language.

Adding a new language (e.g. `es`, `ja`, `ar`, `fr`) requires **only** adding a folder under `packs/<bcp47>/` and optionally running the Wiktionary indexer for that language—**zero core engine rewrites**.

---

## 2. Directory Layout

```text
lingua-engine/
├── docs/
│   ├── ARCHITECTURE.md           # This document
│   ├── DECISIONS.md              # Architecture Decision Records (ADRs)
│   └── DATA_SOURCES_AND_SAFETY.md# Open-source provenance, licenses, safety
├── packs/
│   ├── hi/                       # Hindi language pack
│   │   ├── manifest.json         # Typology (SOV, postpositions, Devanagari)
│   │   ├── lexicon.json          # Core POS/feature-annotated lexicon
│   │   ├── morphology.json       # Inflections, pronoun+postp fusions, copula
│   │   ├── syntax.json           # Clause templates & phrase patterns
│   │   ├── laws.json             # Declarative grammar laws (en, hi, hi-Latn)
│   │   └── ui.json               # Hindi & Hinglish UI strings
│   ├── en/                       # English language pack
│   │   ├── manifest.json         # Typology (SVO, prepositions, Latin)
│   │   ├── lexicon.json
│   │   ├── morphology.json
│   │   ├── syntax.json
│   │   ├── laws.json             # Declarative grammar laws (en, hi, hi-Latn)
│   │   └── ui.json               # English UI strings
│   └── courses/
│       └── en-to-hi-crash-60.json# 1-Hour Hindi Crash Course (for English speakers)
├── lingua_engine/
│   ├── __init__.py
│   ├── pack_loader.py            # Loads & validates language + course packs
│   ├── translit.py               # Deterministic Devanagari <-> Hinglish/ITRANS IME
│   ├── dictionary.py             # SQLite FTS5 bidirectional search & indexing
│   ├── grammar_engine.py         # 5-stage deterministic parser, validator & repairer
│   ├── translator.py             # Offline Argos Translate + gloss fallback
│   ├── chat_crypto.py            # Single-use ephemeral pairing + AES-256-GCM sessions
│   └── server.py                 # Offline-first HTTP + WebSocket server (FastAPI/uvicorn)
├── web/
│   ├── index.html                # High-contrast accessible offline SPA
│   ├── styles.css                # AAA contrast dark theme, large Devanagari typography
│   └── app.js                    # Zero-CDN client (Course, Typing, Dict, Laws, Builder, Chat)
├── scripts/
│   ├── build_dictionary_index.py # Downloads & indexes Kaikki.org Wiktionary JSONL -> SQLite FTS5
│   └── install_offline_models.py # Downloads open-source Argos Translate offline models
├── tests/
│   ├── test_grammar_engine.py    # Deterministic validation & repair tests (HI & EN)
│   ├── test_translit.py          # Phonetic typing & transliteration tests
│   ├── test_dictionary.py        # FTS5 index & search tests
│   └── test_chat_crypto.py       # Single-use key burn & encryption tests
└── data/                         # Local offline indexes & models (gitignored)
```

---

## 3. Deterministic Grammar Engine Pipeline

Every sentence (whether typed freely or assembled in the Sentence Structure Builder) passes through 5 deterministic stages:

1. **Normalize & Tokenize**: Unicode NFC normalization, punctuation splitting, and optional Romanized-to-Devanagari transliteration if the user types Hinglish into a Hindi check.
2. **Morphological Analysis**: Matches tokens against `lexicon.json`, `morphology.fusions`, `morphology.paradigms`, and reverse suffix rules to recover `{lemma, pos, features}`.
3. **Role-Aware Clause AST Construction**: Chunks tokens into phrases and assigns roles (`SUBJ`, `OBJ`, `COMP`, `NEG`, `VERB`, `AUX`), preserving original `surfaceOrder` so word-order errors are explicitly detected.
4. **Phased Declarative Law Evaluation & Repair**:
   - **Phase 1**: Case, pronoun+postposition fusions (`मैं + को → मुझे`), oblique nouns (`लड़का को → लड़के को`), phonological articles (`a apple → an apple`), English pronoun case (`Me am → I am`).
   - **Phase 2**: Negation placement (`नहीं` before verb), English `do/does` + base verb, double negation removal.
   - **Phase 3**: Subject-verb & copula agreement (`मैं...हूँ`, `तुम...हो`, `वह...है`, `हम/आप/वे...हैं`; habitual participle `-ता/-ती/-ते`; English `be` & 3rd-person `-s`).
   - **Phase 4**: Canonical word order linearization (`SOV` for Hindi, `SVO` for English).
5. **Surface Realization & Convergence Check**: Re-renders the repaired AST, runs a verification pass, and emits `{status, violations, corrected, corrected_translit, diffs}` with explanations localized to `ui_lang`.

---

## 4. Offline Ephemeral 1-Use Key Chat Protocol (`lingua-pair-v1`)

- **Same-Device Mode**: Zero network needed. Both users share the local UI with instant offline translation, transliteration, and word-by-word glosses.
- **Two-Device Local LAN Mode (Zero Internet)**:
  1. Host creates an ephemeral RAM-only session with a single-use pairing code (`XXXX-XXXX` or QR link) valid for 120 seconds and max 3 attempts.
  2. Guest connects over local Wi-Fi/hotspot WebSocket and authenticates with `HMAC-SHA256(K_pair, ...)`.
  3. Host verifies the HMAC and **atomically burns the pairing code** (`WAITING_FOR_PEER -> ACTIVE`). Any second device attempting to use the same code is immediately rejected (`4403 PAIRING_CODE_CONSUMED`).
  4. Both sides derive directional AES-256-GCM keys via `HKDF-SHA256` (using ECDH when in a secure context / native client, and authenticated ephemeral key derivation on plain LAN HTTP), wipe `K_pair` from memory, and exchange encrypted messages with monotonic sequence numbers to prevent replay.
  5. Closing the chat wipes all keys and messages from RAM; nothing is written to disk.
