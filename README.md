# Lingua Engine (`lingua-engine`)

**An offline-first, open-source, language-agnostic platform for learning languages, phonetic typing, full-text dictionary search, bilingual grammar laws, deterministic sentence validation & repair, and encrypted offline dual-user chat.**

> Built so **no single language is privileged**. Every language (`hi`, `en`, and future packs like `es`, `ja`, `ar`, `fr`) is a first-class operational pack that can serve as the UI language, source language, or target language.

---

## Core Features

1. **1-Hour Crash Course Engine (Parameterized by `learner_lang -> target_lang`)**
   - Ships with **"Hindi Crash Course — For English Speakers Learning Hindi"** (`en -> hi`): 6 × 10-minute non-school, pattern-first modules with live phonetic Devanagari typing, interactive slot-building drills, and instant checkpoints.
   - Future courses (`hi -> en`, `en -> es`, etc.) plug into the same JSON pack schema with zero core code changes.

2. **Full Offline Indexed Dictionary (SQLite FTS5 + Wiktionary/Kaikki.org)**
   - Search instantaneously in **Devanagari** (`पानी`), **Hinglish / Romanized** (`paani`), or **English** (`water`).
   - Built-in core lexicon works out of the box; reproducible ingestion script builds a full tens-of-thousands-of-entries Wiktionary SQLite FTS5 index offline.

3. **Bilingual Language Laws (Grammar Rules in Multiple Languages)**
   - Read Hindi grammar laws in **English**, **Hindi (Devanagari)**, or **Hinglish (`hi-Latn`)**.
   - Read English grammar laws in **English**, **Hindi (Devanagari)**, or **Hinglish (`hi-Latn`)**.

4. **Deterministic Grammar Engine & Sentence Structure Builder**
   - Type a sentence or assemble tiles in the Sentence Builder.
   - A deterministic, rule-based parser & checker evaluates the sentence against the language's declarative Language Laws, declares it **VALID** or **GRAMMATICALLY INCORRECT**, cites exact Law IDs, and provides a deterministic step-by-step fix.

5. **100% Offline Fluid Translator & Dual-User / Ephemeral 1-Use Key Chat**
   - **Offline Neural Translation:** Uses open-source **Argos Translate** (MIT/CC0) when installed locally, paired with word-by-word dictionary glosses and phonetic transliteration.
   - **Same-Device Mode:** Split-screen / turn-taking chat (with optional 180° face-to-face tabletop mode) so two people on one device can talk in their own languages.
   - **Two-Device Local LAN Mode (No Internet):** Host generates a **single-use ephemeral key** (burned atomically on first join, cannot be reused) establishing an encrypted local WebSocket session (ECDH + HKDF-SHA256 + AES-256-GCM) with zero cloud servers and zero accounts.

6. **High-Contrast, Eye-Friendly Accessibility**
   - Large, clear typography (18px+ UI, 26px+ Devanagari), AAA high-contrast dark theme by default, generous spacing, and full keyboard navigation.

---

## Quick Start (Arch Linux / Linux / macOS)

```bash
git clone https://github.com/Ethan-da-Tech-Wizard/lingua-engine.git
cd lingua-engine

# 1. Create virtual environment and install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. (Optional) Build the full Wiktionary Hindi<->English SQLite FTS5 index
python3 scripts/build_dictionary_index.py --lang Hindi

# 3. (Optional) Install offline Argos Translate Hindi<->English neural models
python3 scripts/install_offline_models.py --pair en-hi

# 4. Run the local offline server
python3 -m lingua_engine.server --host 0.0.0.0 --port 8765
```

Open `http://localhost:8765` in your browser (or `http://<your-lan-ip>:8765` from a second device on the same Wi-Fi/hotspot).

---

## Documentation

- [Architecture & Language Pack Contract](docs/ARCHITECTURE.md)
- [Decision Log (ADRs)](docs/DECISIONS.md)
- [Open-Source Data Sources & Safety](docs/DATA_SOURCES_AND_SAFETY.md)
