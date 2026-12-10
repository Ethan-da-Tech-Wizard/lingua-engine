# Handoff

## State (2026-12-09)
Rewritten from a Python/FastAPI/HTML/CSS localhost app into a **native Rust desktop app** (iced + wgpu).
Old Python/web code is deleted. `cargo test --release`: 5/5 pass. `cargo build --release` succeeds.
The app launched on this machine's Wayland session and ran 8s with no panic/log errors.

**I have NOT visually inspected the UI** (no screenshot tooling was used). First thing to do: run it and look.
Expect possible layout/font polish needed.

## Run
`cd ~/lingua-engine && cargo run --release` (binary: `target/release/lingua-engine`).
Root dir is found via `LINGUA_ROOT`, cwd, or exe-relative `packs/`. Dictionary DB: `data/dictionary.db`
(built with `lingua-index`; already built locally with 39,583 entries, gitignored).

## Layout
- `src/main.rs` — iced GUI (5 screens, "Ink & Saffron" theme, Noto Serif / Noto Serif Devanagari)
- `src/grammar.rs` — deterministic validator/fixer, driven by `packs/*/laws.json` (+ unit tests)
- `src/translit.rs` — Hinglish ⇄ Devanagari (heuristic + override table; not exhaustive)
- `src/dictionary.rs` — FTS5 search, in-memory pack fallback · `src/bin/lingua-index.rs` — builds the DB
- `src/crypto.rs` — 1-use pairing code (burn on join, 120s TTL, 3 tries), HKDF + AES-256-GCM, replay rejection
- `src/translate.rs` — phrase book + dictionary gloss translator · `src/pack.rs` — pack loader
- `packs/` — hi/en language packs + `courses/en-to-hi-crash-60.json`

## Not done / known gaps (honest list)
1. **LAN chat between two devices**: crypto is tested, but no TCP transport or GUI screen yet. Next: tokio
   `TcpListener`, join screen, show code + LAN IP, use `Session` from `crypto.rs`.
2. **Translation quality**: only ~20 phrases + word-by-word glosses. Argos/neural not ported. Don't trust for
   real sentences. Consider an optional `argos` sidecar or CTranslate2 bindings.
3. **Grammar engine** covers the listed laws only (6 Hindi, 7 English), token-heuristic not a full parser.
   Hindi lexicon is ~60 words; sentences with unknown words are mostly passed through.
4. **Transliteration** is rule+override based; uncommon words may romanize/devanagarize imperfectly.
5. Course drill grading is simple; no progress saving. Pronunciation audio absent.
6. Layout hardcoded to 1180×780 start; fonts assume Noto installed (Arch: `noto-fonts`).
7. `docs/ARCHITECTURE.md` / `DECISIONS.md` still describe the old Python stack in places — need a Rust update.
   ADR to add: *why iced* (native GPU, cosmic-text shaping, no web stack). The planned survey of 25 UI
   frameworks was **not completed** (research subagent hit a quota limit); iced was chosen from web-search
   findings only. Alternatives worth trying: Slint, Floem, GPUI, Xilem.

## Adding a language
Create `packs/<code>/{manifest,lexicon,morphology,syntax,laws,ui}.json`. Language-specific rule code for
new grammars still needs a function in `grammar.rs` (the laws' text is data; the checks are Rust).
