#!/usr/bin/env bash
# Download a Kaikki.org (Wiktionary / Wiktextract, CC-BY-SA 4.0) JSONL dump over HTTPS. Plain text only.
# usage: scripts/fetch-dictionary.sh Hindi hi
set -euo pipefail
cd "$(dirname "$0")/.."
LANG_NAME="${1:-Hindi}"; CODE="${2:-hi}"
mkdir -p data/raw
curl -fL --proto '=https' "https://kaikki.org/dictionary/${LANG_NAME}/kaikki.org-dictionary-${LANG_NAME}.jsonl" -o "data/raw/kaikki-${CODE}.jsonl"
echo "saved data/raw/kaikki-${CODE}.jsonl — now run: cargo run --release --bin lingua-index -- ${CODE} data/raw/kaikki-${CODE}.jsonl"
