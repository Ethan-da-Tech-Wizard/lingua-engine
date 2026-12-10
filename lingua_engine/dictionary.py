"""Offline SQLite FTS5 bidirectional dictionary search engine."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from lingua_engine.pack_loader import PackRegistry, ROOT_DIR
from lingua_engine.translit import devanagari_to_roman, has_devanagari, roman_to_devanagari

DEFAULT_DB_PATH = ROOT_DIR / "data" / "dictionary.db"


class DictionaryEngine:
    """Fast offline FTS5 search over Wiktionary + core language packs."""

    def __init__(self, registry: PackRegistry, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.registry = registry
        self.db_path = db_path

    def stats(self) -> dict[str, Any]:
        if not self.db_path.exists():
            total = sum(len(p.lexicon) for p in self.registry.languages.values())
            return {"indexed_entries": total, "backend": "pack_memory", "db_exists": False}
        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM entries;").fetchone()[0]
            by_lang = dict(conn.execute("SELECT lang, COUNT(*) FROM entries GROUP BY lang;").fetchall())
        return {"indexed_entries": total, "by_lang": by_lang, "backend": "sqlite_fts5", "db_exists": True}

    def _sanitize_fts(self, query: str) -> str:
        # Keep word tokens safe for FTS5 MATCH syntax
        tokens = re.findall(r"[\w\u0900-\u097F]+", query, flags=re.UNICODE)
        if not tokens:
            return ""
        return " AND ".join(f'"{t}"*' for t in tokens[:6])

    def search(
        self,
        query: str,
        lang: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        q = query.strip()
        if not q:
            return []

        if not self.db_path.exists():
            return self._search_memory(q, lang=lang, limit=limit)

        results: list[dict[str, Any]] = []
        seen_ids: set[int] = set()

        # Also convert Romanized query to Devanagari so typing "paani" hits "पानी" directly!
        deva_alt = roman_to_devanagari(q) if (not has_devanagari(q) and q.isascii()) else ""

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row

            # 1. Exact headword / translit matches first
            exact_terms = [q]
            if deva_alt and deva_alt != q:
                exact_terms.append(deva_alt)

            for term in exact_terms:
                sql = """
                    SELECT * FROM entries
                    WHERE (headword = ? OR lower(translit) = lower(?))
                """
                params: list[Any] = [term, term]
                if lang:
                    sql += " AND (lang = ? OR target_lang = ?)"
                    params.extend([lang, lang])
                sql += " ORDER BY priority DESC, length(headword) ASC LIMIT ?"
                params.append(limit)
                for row in conn.execute(sql, params):
                    if row["id"] not in seen_ids:
                        seen_ids.add(row["id"])
                        results.append(self._row_to_dict(row))

            # 2. FTS5 full-text match across headword, translit, and glosses
            if len(results) < limit:
                fts_queries = [self._sanitize_fts(q)]
                if deva_alt and deva_alt != q:
                    fts_queries.append(self._sanitize_fts(deva_alt))

                for fq in fts_queries:
                    if not fq or len(results) >= limit:
                        continue
                    sql = """
                        SELECT e.* FROM entries_fts f
                        JOIN entries e ON e.id = f.rowid
                        WHERE entries_fts MATCH ?
                    """
                    params = [fq]
                    if lang:
                        sql += " AND (e.lang = ? OR e.target_lang = ?)"
                        params.extend([lang, lang])
                    sql += " ORDER BY e.priority DESC, bm25(entries_fts) ASC LIMIT ?"
                    params.append(limit)
                    try:
                        for row in conn.execute(sql, params):
                            if row["id"] not in seen_ids:
                                seen_ids.add(row["id"])
                                results.append(self._row_to_dict(row))
                                if len(results) >= limit:
                                    break
                    except sqlite3.OperationalError:
                        continue

        return results[:limit]

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        headword = row["headword"]
        translit = row["translit"] or (devanagari_to_roman(headword) if has_devanagari(headword) else "")
        try:
            examples = json.loads(row["examples"]) if row["examples"] else []
        except json.JSONDecodeError:
            examples = []
        return {
            "id": row["id"],
            "lang": row["lang"],
            "target_lang": row["target_lang"],
            "headword": headword,
            "translit": translit,
            "pos": row["pos"],
            "gender": row["gender"],
            "ipa": row["ipa"],
            "glosses": row["glosses"],
            "examples": examples,
            "source": row["source"],
        }

    def _search_memory(self, query: str, lang: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        ql = query.lower()
        deva_alt = roman_to_devanagari(query) if query.isascii() else ""
        hits = []
        for code, pack in self.registry.languages.items():
            if lang and code != lang and lang not in (pack.manifest.get("id"), "en", "hi"):
                continue
            for item in pack.lexicon:
                lemma = item.get("lemma", "")
                translit = next(iter((item.get("translit") or {}).values()), "")
                gloss_str = " ; ".join((item.get("glosses") or {}).values())
                hay = f"{lemma} {translit} {gloss_str}".lower()
                if ql in hay or (deva_alt and deva_alt in lemma):
                    hits.append(
                        {
                            "id": item.get("id"),
                            "lang": code,
                            "target_lang": "en" if code != "en" else "hi",
                            "headword": lemma,
                            "translit": translit,
                            "pos": item.get("pos", "").lower(),
                            "gender": (item.get("features") or {}).get("gender", ""),
                            "ipa": item.get("ipa", ""),
                            "glosses": gloss_str,
                            "examples": item.get("examples", []),
                            "source": "pack_core",
                        }
                    )
        return hits[:limit]
