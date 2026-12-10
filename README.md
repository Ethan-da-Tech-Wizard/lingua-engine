# lingua

Offline, open-source, **native desktop** language instrument. Rust + [iced](https://iced.rs) (GPU/wgpu) +
cosmic-text/HarfRust for real Devanagari shaping. No browser, no web server, no CSS, no Electron.

Currently ships **Hindi ⇄ English**. Every language is a data pack (`packs/<code>/`), so more languages
need no core code changes.

## Run

```bash
git clone https://github.com/Ethan-da-Tech-Wizard/lingua-engine && cd lingua-engine
cargo run --release            # needs Rust stable + Noto Serif / Noto Serif Devanagari fonts
```

Optional: build the 39k-entry Wiktionary dictionary (plain-text JSONL from Kaikki.org, CC-BY-SA 4.0):

```bash
./scripts/fetch-dictionary.sh Hindi hi
cargo run --release --bin lingua-index -- hi data/raw/kaikki-hi.jsonl
```

Without it the app still works using the built-in pack lexicons.

## What's in it

| Screen | Status |
|---|---|
| **Crash Course** — 6×10 min "Hindi for English speakers", live phonetic typing, tile-building drills | working |
| **Words** — offline FTS5 search by Devanagari / Hinglish / English, plus a typing pad | working |
| **Laws** — grammar laws written in English, Hindi and Hinglish | working |
| **Sentence Engine** — deterministic validator + fixer (Hindi & English) citing law IDs | working |
| **Talk** — two people, one device, two languages; transliteration + word glosses | working |
| 2-device encrypted LAN chat (1-use key) | **crypto core done & tested; network + GUI not wired yet** |
| Offline neural translation (Argos) | not ported yet (phrase book + dictionary glosses today) |

```bash
cargo test --release     # grammar engine + crypto tests
```

See [HANDOFF.md](HANDOFF.md) and [docs/](docs/). MIT licensed; dictionary data © Wiktionary contributors (CC-BY-SA 4.0).
