#!/usr/bin/env python3
"""
Safe, reproducible open-source dictionary indexer for lingua-engine.

Downloads official Kaikki.org (Wiktionary / Wiktextract, CC-BY-SA 4.0) JSONL dumps
over HTTPS, parses them safely as plain JSON (never eval/pickle), and builds a fast
multi-language SQLite FTS5 bidirectional search index in data/dictionary.db.

Usage:
    python3 scripts/build_dictionary_index.py --lang Hindi --code hi
    python3 scripts/build_dictionary_index.py --local-only
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "dictionary.db"

KAIKKI_URL_TEMPLATE = "https://kaikki.org/dictionary/{lang}/kaikki.org-dictionary-{lang}.jsonl"


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lang TEXT NOT NULL,
            target_lang TEXT NOT NULL,
            headword TEXT NOT NULL,
            translit TEXT NOT NULL DEFAULT '',
            pos TEXT NOT NULL DEFAULT '',
            gender TEXT NOT NULL DEFAULT '',
            ipa TEXT NOT NULL DEFAULT '',
            glosses TEXT NOT NULL,
            examples TEXT NOT NULL DEFAULT '[]',
            source TEXT NOT NULL DEFAULT 'wiktionary',
            priority INTEGER NOT NULL DEFAULT 10
        );
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_lang ON entries(lang, target_lang);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_headword ON entries(headword);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_translit ON entries(translit);")
    conn.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
            headword,
            translit,
            glosses,
            pos,
            lang UNINDEXED,
            target_lang UNINDEXED,
            content='entries',
            content_rowid='id',
            tokenize='unicode61'
        );
        """
    )
    conn.commit()


def rebuild_fts(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO entries_fts(entries_fts) VALUES('rebuild');")
    conn.commit()


def download_kaikki(lang_name: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 1_000_000:
        print(f"[cache] Using existing verified dump: {dest} ({dest.stat().st_size / 1e6:.1f} MB)")
        return dest

    url = KAIKKI_URL_TEMPLATE.format(lang=lang_name)
    print(f"[download] Fetching {url} ...")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "lingua-engine-indexer/1.0 (open-source offline dictionary builder)"},
    )
    tmp_path = dest.with_suffix(".jsonl.part")
    bytes_read = 0
    with urllib.request.urlopen(req, timeout=120) as resp, tmp_path.open("wb") as out:
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
            bytes_read += len(chunk)
            if bytes_read % (20 * 1024 * 1024) < len(chunk):
                print(f"  ... {bytes_read / 1e6:.1f} MB downloaded", flush=True)
    tmp_path.rename(dest)
    print(f"[download] Complete: {dest} ({bytes_read / 1e6:.1f} MB)")
    return dest


def extract_translit(obj: dict) -> str:
    for form in obj.get("forms") or []:
        tags = form.get("tags") or []
        if "romanization" in tags and form.get("form"):
            return str(form["form"]).strip()
    return ""


def extract_ipa(obj: dict) -> str:
    for snd in obj.get("sounds") or []:
        if snd.get("ipa"):
            return str(snd["ipa"]).strip()
    return ""


def extract_gender(obj: dict) -> str:
    for tpl in obj.get("head_templates") or []:
        args = tpl.get("args") or {}
        g = args.get("g") or args.get("1")
        if g in {"m", "f", "mf", "n", "m-p", "f-p"}:
            return str(g)
    return ""


def index_kaikki_jsonl(conn: sqlite3.Connection, jsonl_path: Path, lang_code: str, max_entries: int = 0) -> int:
    conn.execute("DELETE FROM entries WHERE lang = ? AND source = 'wiktionary';", (lang_code,))
    conn.commit()

    batch: list[tuple] = []
    count = 0
    with jsonl_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue

            word = (obj.get("word") or "").strip()
            if not word:
                continue

            senses = obj.get("senses") or []
            gloss_list: list[str] = []
            examples: list[dict] = []
            for s in senses:
                for g in s.get("glosses") or []:
                    g_clean = str(g).strip()
                    if g_clean and g_clean not in gloss_list:
                        gloss_list.append(g_clean)
                for ex in (s.get("examples") or [])[:2]:
                    txt = (ex.get("text") or "").strip()
                    eng = (ex.get("english") or ex.get("translation") or "").strip()
                    rom = (ex.get("roman") or "").strip()
                    if txt and len(examples) < 3:
                        examples.append({"text": txt, "roman": rom, "translation": eng})

            if not gloss_list:
                continue

            pos = str(obj.get("pos") or "").strip().lower()
            translit = extract_translit(obj)
            ipa = extract_ipa(obj)
            gender = extract_gender(obj)

            batch.append(
                (
                    lang_code,
                    "en",
                    word,
                    translit,
                    pos,
                    gender,
                    ipa,
                    " ; ".join(gloss_list[:6]),
                    json.dumps(examples, ensure_ascii=False),
                    "wiktionary",
                    5,
                )
            )
            count += 1
            if len(batch) >= 5000:
                conn.executemany(
                    """
                    INSERT INTO entries
                    (lang, target_lang, headword, translit, pos, gender, ipa, glosses, examples, source, priority)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    batch,
                )
                conn.commit()
                batch.clear()
                if count % 25000 == 0:
                    print(f"  ... indexed {count:,} entries", flush=True)

            if max_entries and count >= max_entries:
                break

    if batch:
        conn.executemany(
            """
            INSERT INTO entries
            (lang, target_lang, headword, translit, pos, gender, ipa, glosses, examples, source, priority)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            batch,
        )
        conn.commit()
    return count


def index_builtin_packs(conn: sqlite3.Connection) -> int:
    packs_dir = ROOT / "packs"
    if not packs_dir.exists():
        return 0
    conn.execute("DELETE FROM entries WHERE source = 'pack_core';")
    conn.commit()
    total = 0
    for lex_file in sorted(packs_dir.glob("*/lexicon.json")):
        lang_code = lex_file.parent.name
        data = json.loads(lex_file.read_text(encoding="utf-8"))
        rows = []
        for item in data:
            headword = item.get("lemma", "")
            translit_map = item.get("translit") or {}
            translit = next(iter(translit_map.values()), "") if isinstance(translit_map, dict) else str(translit_map)
            glosses = item.get("glosses") or {}
            # Store all available gloss languages so search works in any direction
            if isinstance(glosses, dict):
                gloss_str = " ; ".join(f"{v}" for v in glosses.values() if v)
            else:
                gloss_str = str(glosses)
            pos = str(item.get("pos", "")).lower()
            gender = str((item.get("features") or {}).get("gender", ""))
            rows.append(
                (
                    lang_code,
                    "en" if lang_code != "en" else "hi",
                    headword,
                    translit,
                    pos,
                    gender,
                    item.get("ipa", ""),
                    gloss_str,
                    json.dumps(item.get("examples", []), ensure_ascii=False),
                    "pack_core",
                    100,
                )
            )
        if rows:
            conn.executemany(
                """
                INSERT INTO entries
                (lang, target_lang, headword, translit, pos, gender, ipa, glosses, examples, source, priority)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            total += len(rows)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Build offline SQLite FTS5 dictionary index for lingua-engine.")
    parser.add_argument("--lang", default="Hindi", help="Kaikki.org language name (e.g. Hindi, Spanish, Japanese)")
    parser.add_argument("--code", default="hi", help="BCP-47 language code (e.g. hi, es, ja)")
    parser.add_argument("--local-only", action="store_true", help="Only index built-in packs without downloading")
    parser.add_argument("--max-entries", type=int, default=0, help="Optional cap for testing (0 = all)")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    pack_count = index_builtin_packs(conn)
    print(f"[packs] Indexed {pack_count:,} core pack entries.")

    if not args.local_only:
        jsonl_path = RAW_DIR / f"kaikki-{args.code}.jsonl"
        download_kaikki(args.lang, jsonl_path)
        wiki_count = index_kaikki_jsonl(conn, jsonl_path, args.code, max_entries=args.max_entries)
        print(f"[wiktionary] Indexed {wiki_count:,} {args.lang} ({args.code}) entries.")

    print("[fts5] Rebuilding full-text search index...")
    rebuild_fts(conn)
    total = conn.execute("SELECT COUNT(*) FROM entries;").fetchone()[0]
    conn.close()
    print(f"[done] SQLite FTS5 dictionary ready at {DB_PATH} ({total:,} total entries).")


if __name__ == "__main__":
    main()
