//! `lingua-index` — build the offline SQLite FTS5 dictionary from the core packs and an optional
//! Kaikki.org (Wiktionary, CC-BY-SA 4.0) JSONL dump.
//!
//!   ./scripts/fetch-dictionary.sh Hindi hi        # downloads data/raw/kaikki-hi.jsonl
//!   cargo run --release --bin lingua-index -- hi data/raw/kaikki-hi.jsonl
//!   cargo run --release --bin lingua-index            # packs only

use lingua_engine::pack::PackRegistry;
use rusqlite::{params, Connection};
use std::io::{BufRead, BufReader};

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let root = lingua_engine::find_root();
    std::fs::create_dir_all(root.join("data")).expect("create data/");
    let mut conn = Connection::open(root.join("data/dictionary.db")).expect("open db");
    conn.execute_batch(
        "PRAGMA journal_mode=WAL;
         DROP TABLE IF EXISTS entries_fts; DROP TABLE IF EXISTS entries;
         CREATE TABLE entries(id INTEGER PRIMARY KEY AUTOINCREMENT, lang TEXT NOT NULL, headword TEXT NOT NULL,
           translit TEXT NOT NULL DEFAULT '', pos TEXT NOT NULL DEFAULT '', gender TEXT NOT NULL DEFAULT '',
           ipa TEXT NOT NULL DEFAULT '', glosses TEXT NOT NULL, source TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 5);
         CREATE INDEX idx_hw ON entries(headword); CREATE INDEX idx_tr ON entries(translit);
         CREATE VIRTUAL TABLE entries_fts USING fts5(headword, translit, glosses, pos, content='entries', content_rowid='id', tokenize='unicode61');",
    )
    .expect("schema");

    let tx = conn.transaction().expect("tx");
    let reg = PackRegistry::load_from(&root);
    let mut n_pack = 0;
    for (code, p) in &reg.languages {
        for l in &p.lexicon {
            tx.execute(
                "INSERT INTO entries(lang,headword,translit,pos,gender,glosses,source,priority) VALUES(?,?,?,?,?,?,'pack_core',100)",
                params![
                    code,
                    l.lemma,
                    l.translit.values().next().cloned().unwrap_or_default(),
                    l.pos.to_lowercase(),
                    l.features.get("gender").cloned().unwrap_or_default(),
                    l.glosses.values().cloned().collect::<Vec<_>>().join(" ; ")
                ],
            )
            .expect("insert pack");
            n_pack += 1;
        }
    }
    println!("packs: {n_pack} entries");

    let mut n_wik = 0;
    if args.len() >= 2 {
        let (code, path) = (&args[0], &args[1]);
        let f = std::fs::File::open(path).unwrap_or_else(|e| panic!("cannot open {path}: {e}"));
        for line in BufReader::new(f).lines().map_while(Result::ok) {
            let Ok(v) = serde_json::from_str::<serde_json::Value>(&line) else { continue };
            let Some(word) = v["word"].as_str() else { continue };
            let mut glosses: Vec<String> = Vec::new();
            for s in v["senses"].as_array().into_iter().flatten() {
                for g in s["glosses"].as_array().into_iter().flatten().filter_map(|g| g.as_str()) {
                    if !glosses.iter().any(|x| x == g) {
                        glosses.push(g.to_string());
                    }
                }
            }
            if glosses.is_empty() {
                continue;
            }
            let translit = v["forms"]
                .as_array()
                .into_iter()
                .flatten()
                .find(|f| f["tags"].as_array().map(|t| t.iter().any(|x| x == "romanization")).unwrap_or(false))
                .and_then(|f| f["form"].as_str())
                .unwrap_or("");
            let ipa = v["sounds"].as_array().into_iter().flatten().find_map(|s| s["ipa"].as_str()).unwrap_or("");
            tx.execute(
                "INSERT INTO entries(lang,headword,translit,pos,ipa,glosses,source,priority) VALUES(?,?,?,?,?,?,'wiktionary',5)",
                params![code, word, translit, v["pos"].as_str().unwrap_or(""), ipa, glosses.into_iter().take(6).collect::<Vec<_>>().join(" ; ")],
            )
            .expect("insert wik");
            n_wik += 1;
        }
        println!("wiktionary({code}): {n_wik} entries");
    }
    tx.execute("INSERT INTO entries_fts(entries_fts) VALUES('rebuild')", []).expect("fts");
    tx.commit().expect("commit");
    println!("done: data/dictionary.db ({} entries)", n_pack + n_wik);
}
