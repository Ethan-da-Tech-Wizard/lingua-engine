//! Native Rust SQLite FTS5 bidirectional offline dictionary engine.

use crate::pack::PackRegistry;
use crate::translit::{devanagari_to_roman, has_devanagari, roman_to_devanagari};
use rusqlite::{params, Connection};
use std::collections::HashSet;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone)]
pub struct DictEntry {
    pub id: i64,
    pub lang: String,
    pub headword: String,
    pub translit: String,
    pub pos: String,
    pub gender: String,
    pub ipa: String,
    pub glosses: String,
    pub source: String,
}

#[derive(Debug, Clone)]
pub struct DictionaryEngine {
    db_path: PathBuf,
    total_indexed: usize,
    mem: Vec<DictEntry>,
}

impl DictionaryEngine {
    pub fn open(root: &Path, registry: &PackRegistry) -> Self {
        let db_path = root.join("data").join("dictionary.db");
        let total_indexed = if db_path.exists() {
            Connection::open(&db_path)
                .ok()
                .and_then(|c| c.query_row("SELECT COUNT(*) FROM entries", [], |r| r.get::<_, i64>(0)).ok())
                .map(|n| n as usize)
                .unwrap_or(0)
        } else {
            registry.languages.values().map(|p| p.lexicon.len()).sum()
        };
        let mut mem = Vec::new();
        for (code, p) in &registry.languages {
            for (i, l) in p.lexicon.iter().enumerate() {
                mem.push(DictEntry {
                    id: -(mem.len() as i64) - 1,
                    lang: code.clone(),
                    headword: l.lemma.clone(),
                    translit: l.translit.values().next().cloned().unwrap_or_default(),
                    pos: l.pos.to_lowercase(),
                    gender: l.features.get("gender").cloned().unwrap_or_default(),
                    ipa: String::new(),
                    glosses: l.glosses.values().cloned().collect::<Vec<_>>().join(" ; "),
                    source: format!("pack_core#{i}"),
                });
            }
        }
        Self { db_path, total_indexed, mem }
    }

    fn search_mem(&self, q: &str, limit: usize) -> Vec<DictEntry> {
        let ql = q.to_lowercase();
        let deva = if !has_devanagari(q) && q.is_ascii() { roman_to_devanagari(q) } else { String::new() };
        self.mem
            .iter()
            .filter(|e| {
                e.headword == q
                    || (!deva.is_empty() && e.headword == deva)
                    || e.translit.to_lowercase() == ql
                    || e.glosses.to_lowercase().contains(&ql)
            })
            .take(limit)
            .cloned()
            .collect()
    }

    pub fn total_entries(&self) -> usize {
        self.total_indexed
    }

    fn sanitize_fts(query: &str) -> String {
        let tokens: Vec<String> = query
            .split(|c: char| !c.is_alphanumeric() && !('\u{0900}'..='\u{097F}').contains(&c))
            .filter(|s| !s.is_empty())
            .take(6)
            .map(|t| format!("\"{t}\"*"))
            .collect();
        tokens.join(" AND ")
    }

    pub fn search(&self, query: &str, limit: usize) -> Vec<DictEntry> {
        let q = query.trim();
        if q.is_empty() {
            return Vec::new();
        }
        if !self.db_path.exists() {
            return self.search_mem(q, limit);
        }
        let Ok(conn) = Connection::open(&self.db_path) else {
            return self.search_mem(q, limit);
        };

        let mut results = Vec::new();
        let mut seen = HashSet::new();

        let deva_alt = if !has_devanagari(q) && q.is_ascii() {
            roman_to_devanagari(q)
        } else {
            String::new()
        };

        // 1. Exact headword / translit matches first
        let mut exact_terms = vec![q.to_string()];
        if !deva_alt.is_empty() && deva_alt != q {
            exact_terms.push(deva_alt.clone());
        }

        for term in &exact_terms {
            if let Ok(mut stmt) = conn.prepare(
                "SELECT id, lang, headword, translit, pos, gender, ipa, glosses, source
                 FROM entries
                 WHERE headword = ?1 OR lower(translit) = lower(?1)
                 ORDER BY priority DESC, length(headword) ASC
                 LIMIT ?2",
            ) {
                if let Ok(rows) = stmt.query_map(params![term, limit as i64], Self::map_row) {
                    for entry in rows.flatten() {
                        if seen.insert(entry.id) {
                            results.push(entry);
                        }
                    }
                }
            }
        }

        // 2. FTS5 full-text search
        if results.len() < limit {
            let mut fts_queries = vec![Self::sanitize_fts(q)];
            if !deva_alt.is_empty() && deva_alt != q {
                fts_queries.push(Self::sanitize_fts(&deva_alt));
            }
            for fq in fts_queries {
                if fq.is_empty() || results.len() >= limit {
                    continue;
                }
                if let Ok(mut stmt) = conn.prepare(
                    "SELECT e.id, e.lang, e.headword, e.translit, e.pos, e.gender, e.ipa, e.glosses, e.source
                     FROM entries_fts f
                     JOIN entries e ON e.id = f.rowid
                     WHERE entries_fts MATCH ?1
                     ORDER BY e.priority DESC, bm25(entries_fts) ASC
                     LIMIT ?2",
                ) {
                    if let Ok(rows) = stmt.query_map(params![fq, limit as i64], Self::map_row) {
                        for entry in rows.flatten() {
                            if seen.insert(entry.id) {
                                results.push(entry);
                                if results.len() >= limit {
                                    break;
                                }
                            }
                        }
                    }
                }
            }
        }

        if results.is_empty() {
            return self.search_mem(q, limit);
        }
        results.truncate(limit);
        results
    }

    fn map_row(r: &rusqlite::Row<'_>) -> rusqlite::Result<DictEntry> {
        let headword: String = r.get(2)?;
        let raw_translit: String = r.get(3)?;
        let translit = if raw_translit.is_empty() && has_devanagari(&headword) {
            devanagari_to_roman(&headword)
        } else {
            raw_translit
        };
        Ok(DictEntry {
            id: r.get(0)?,
            lang: r.get(1)?,
            headword,
            translit,
            pos: r.get(4)?,
            gender: r.get(5)?,
            ipa: r.get(6)?,
            glosses: r.get(7)?,
            source: r.get(8)?,
        })
    }
}
