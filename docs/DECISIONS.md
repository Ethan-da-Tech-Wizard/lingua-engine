# Architecture Decision Records (ADRs)

This log documents every key engineering and safety decision made for `lingua-engine` and **why**.

---

## ADR-001: Python (FastAPI + SQLite FTS5) Backend + Zero-CDN Vanilla HTML/CSS/JS Frontend
- **Decision:** Build the local server in Python (`fastapi` + `uvicorn` + `sqlite3` FTS5 + `cryptography`) and the UI in clean, zero-dependency, zero-CDN HTML/CSS/JS.
- **Why:**
  1. **100% Offline Guarantee:** No external Google Fonts, CDNs, or npm runtime fetches required. Once installed, the app runs completely disconnected from the internet.
  2. **Open-Source Ecosystem Fit:** Python natively runs `argostranslate` (offline neural translation), `sqlite3` FTS5 (millisecond full-text dictionary search), and `cryptography` (audited AES-GCM/HKDF/ECDH).
  3. **Minimal Attack Surface:** Zero untrusted third-party JS bundles; everything is auditable plain source code.

## ADR-002: Kaikki.org Wiktionary JSONL -> Local SQLite FTS5 for Dictionary Data
- **Decision:** Use Kaikki.org's machine-readable Wiktionary JSONL dumps (CC-BY-SA 4.0 / GFDL) compiled locally into SQLite FTS5, alongside a curated built-in core lexicon in `packs/`.
- **Why:**
  1. **Safest Data Acquisition:** Plain UTF-8 JSONL text files from a well-known Wikimedia/Wiktextract mirror—no proprietary scrapers, no opaque binaries, no untrusted archives.
  2. **Accuracy & Depth:** Includes Devanagari headwords, Romanizations/transliterations, IPA, parts of speech, grammatical gender, and multi-sense English definitions.
  3. **Multi-Language Scalability:** Kaikki.org publishes identical JSONL schemas for 100+ languages, so indexing Spanish, Japanese, Arabic, etc. uses the exact same script.
  4. **Git Repo Cleanliness:** Raw 160MB dumps and compiled `.db` files stay in gitignored `data/`, while the curated core pack works out of the box immediately on `git clone`.

## ADR-003: Deterministic Rule-Based Grammar Engine Over LLM-Only Checking
- **Decision:** Implement a 5-stage deterministic parser, rule evaluator, and AST repair engine driven by declarative `packs/<lang>/laws.json` files.
- **Why:**
  1. **Deterministic & Explainable:** Same input always produces the exact same verdict (`VALID` or `GRAMMATICALLY_INCORRECT`), exact Law IDs, and exact deterministic repair.
  2. **100% Offline & Instant:** Runs in <5ms on any CPU without needing a GPU or LLM weights.
  3. **Bilingual Laws Built-In:** Every rule carries parallel explanations (`en`, `hi`, `hi-Latn`, extensible to any language) so learners can read grammar laws in either language.

## ADR-004: Argos Translate (MIT/CC0) + Local Dictionary Gloss Fallback for Offline Translation
- **Decision:** Integrate Argos Translate (`argostranslate`) for fluid offline neural translation (`en <-> hi`), automatically enhanced with our local transliterator and word-by-word dictionary glosses, and gracefully falling back to phrase/lexicon translation if neural models haven't been downloaded yet.
- **Why:**
  1. **Truly Open Source & Offline:** MIT/CC0 licensed, runs locally on CPU via CTranslate2 without cloud APIs.
  2. **More Fluid & Educational Than Google Translate:** Every translated message shows target script, phonetic transliteration, original text, and interactive word-by-word glosses.

## ADR-005: Atomic 1-Use Ephemeral Pairing Keys for Offline LAN Chat
- **Decision:** Implement single-use pairing tokens with 120-second TTL, 3-attempt lockout, atomic burn on first join, RAM-only session state, and authenticated AES-256-GCM encryption.
- **Why:**
  1. **Stranger-Safe Without Internet:** Two people can connect on a local hotspot/Wi-Fi without exchanging phone numbers, accounts, or trusting a cloud server.
  2. **No Replay or Reuse:** Once the guest joins, the pairing key is immediately destroyed and can never be used by a third device.

## ADR-006: High-Contrast, Low-Eye-Strain Accessibility as Default
- **Decision:** Use a dark AAA high-contrast palette (`#0d1117` background, `#f0f6fc` text, `#58a6ff` / `#3fb950` / `#ff7b72` accents), generous spacing, 18px base UI font, and 26px+ Devanagari script sizing.
- **Why:** Directly supports users with eye strain or visual fatigue, ensuring Devanagari vowel marks (*matras*) are unmistakably legible without squinting.
