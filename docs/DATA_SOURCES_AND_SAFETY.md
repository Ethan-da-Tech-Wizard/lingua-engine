# Open-Source Data Sources & Safety Verification

All data and libraries used by `lingua-engine` are strictly open-source, obtained from official repositories/mirrors, and verified as safe plain-text or audited open-source packages.

## 1. Dictionary & Lexical Data

| Source | Content | License | Format | Official URL |
| :--- | :--- | :--- | :--- | :--- |
| **Kaikki.org / Wiktionary (Wiktextract)** | Full Hindi (and other languages) dictionary: headwords, senses, English glosses, POS, gender, IPA, Romanizations | CC-BY-SA 4.0 & GFDL | Plain UTF-8 JSONL | `https://kaikki.org/dictionary/Hindi/kaikki.org-dictionary-Hindi.jsonl` |
| **Built-in Curated Language Packs (`packs/`)** | High-frequency Hindi & English core lexicons, morphology tables, bilingual grammar laws, 1-hour crash course | MIT | Plain UTF-8 JSON | Included in this repository |

### Attribution Requirement (CC-BY-SA 4.0)
Dictionary entries imported from Kaikki.org originate from **Wiktionary contributors** and are extracted by **Wiktextract** (Tatu Ylonen, Kaikki.org). When redistributing compiled Wiktionary indexes, retain attribution to Wiktionary and Kaikki.org under CC-BY-SA 4.0.

## 2. Offline Translation & NLP Libraries

| Package | Purpose | License | Source |
| :--- | :--- | :--- | :--- |
| **Argos Translate (`argostranslate`)** | Offline neural machine translation (`en <-> hi` and 30+ language pairs) | MIT / CC0 | PyPI / GitHub (`argosopentech/argos-translate`) |
| **FastAPI & Uvicorn** | Local offline HTTP + WebSocket server | MIT / BSD-3 | PyPI |
| **SQLite3 (FTS5)** | Built-in Python stdlib full-text search index | Public Domain | Python stdlib |
| **cryptography** | Audited HKDF-SHA256, HMAC-SHA256, X25519/ECDH, AES-256-GCM | Apache-2.0 / BSD-3 | PyPI |

## 3. Data Acquisition Safety Protocol

1. **HTTPS Only:** All dataset downloads use verified HTTPS endpoints (`kaikki.org`, `pypi.org`, official Argos Translate package index).
2. **Plain Data Ingestion Only:** Dictionary ingestion scripts parse JSONL line-by-line with `json.loads()` (never `eval`, never `pickle`, never shell execution).
3. **No Executable Downloads:** We never download untrusted binaries or scraped HTML blobs.
4. **Offline Self-Sufficiency:** All transliteration, grammar checking, crash course drills, and built-in lexicon lookups are self-built in pure Python and JavaScript with zero external API calls.
