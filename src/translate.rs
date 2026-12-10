//! Offline translator: curated phrase book + dictionary-gloss fallback. (Neural Argos models are an optional future add-on.)

use crate::dictionary::DictionaryEngine;
use crate::translit::{devanagari_to_roman, has_devanagari, roman_to_devanagari};

const PHRASES: &[(&str, &str)] = &[
    ("hello", "नमस्ते"),
    ("hi", "नमस्ते"),
    ("thank you", "धन्यवाद"),
    ("thanks", "धन्यवाद"),
    ("please", "कृपया"),
    ("i am fine", "मैं ठीक हूँ"),
    ("how are you", "आप कैसे हैं?"),
    ("what is your name", "आपका नाम क्या है?"),
    ("i need water", "मुझे पानी चाहिए"),
    ("i need help", "मुझे मदद चाहिए"),
    ("where is the market", "बाज़ार कहाँ है?"),
    ("i am learning hindi", "मैं हिंदी सीख रहा हूँ"),
    ("i eat an apple", "मैं सेब खाता हूँ"),
    ("i drink tea", "मैं चाय पीता हूँ"),
    ("see you again", "फिर मिलेंगे"),
    ("this is good", "यह अच्छा है"),
    ("are you ready", "क्या आप तैयार हैं?"),
    ("yes", "हाँ"),
    ("no", "नहीं"),
];

#[derive(Debug, Clone)]
pub struct Gloss {
    pub token: String,
    pub translit: String,
    pub meaning: String,
}

#[derive(Debug, Clone)]
pub struct Translation {
    pub src_text: String,
    pub tgt_text: String,
    pub translit: String,
    pub engine: &'static str,
    pub gloss: Vec<Gloss>,
}

fn words(s: &str) -> Vec<String> {
    s.split(|c: char| !c.is_alphanumeric() && !('\u{0900}'..='\u{097F}').contains(&c))
        .filter(|w| !w.is_empty())
        .map(String::from)
        .collect()
}

fn first_gloss(g: &str) -> String {
    g.split([';', ',']).next().unwrap_or("").trim().to_string()
}

pub fn gloss(dict: &DictionaryEngine, text: &str) -> Vec<Gloss> {
    words(text)
        .into_iter()
        .take(24)
        .map(|w| {
            let hit = dict.search(&w, 1).into_iter().next();
            Gloss {
                translit: if has_devanagari(&w) { devanagari_to_roman(&w) } else { hit.as_ref().map(|h| h.translit.clone()).unwrap_or_default() },
                meaning: hit.map(|h| first_gloss(&h.glosses)).unwrap_or_default(),
                token: w,
            }
        })
        .collect()
}

pub fn translate(dict: &DictionaryEngine, text: &str, src: &str, tgt: &str) -> Translation {
    let raw = text.trim();
    let norm = if src == "hi" && !has_devanagari(raw) && raw.chars().any(|c| c.is_alphabetic()) {
        roman_to_devanagari(raw)
    } else {
        raw.to_string()
    };
    let key = norm.to_lowercase().trim_end_matches(['?', '!', '.', '।']).trim().to_string();
    let rt = |s: &str| if has_devanagari(s) { devanagari_to_roman(s) } else { String::new() };

    if src == tgt {
        return Translation { translit: rt(&norm), gloss: gloss(dict, &norm), tgt_text: norm.clone(), src_text: norm, engine: "identity" };
    }
    if src == "en" && tgt == "hi" {
        if let Some((_, hi)) = PHRASES.iter().find(|(e, _)| *e == key) {
            return Translation { src_text: norm, tgt_text: hi.to_string(), translit: rt(hi), engine: "phrase book", gloss: gloss(dict, hi) };
        }
    }
    if src == "hi" && tgt == "en" {
        if let Some((e, _)) = PHRASES.iter().find(|(_, h)| h.trim_end_matches(['?', '।']) == key) {
            let mut c = e.chars();
            let cap = c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default();
            return Translation { translit: rt(&norm), gloss: gloss(dict, &norm), src_text: norm, tgt_text: cap, engine: "phrase book" };
        }
    }
    // Word-by-word dictionary fallback
    let out: Vec<String> = words(&norm)
        .into_iter()
        .map(|w| match dict.search(&w, 1).into_iter().next() {
            Some(h) if tgt == "hi" && h.lang == "hi" => h.headword,
            Some(h) if tgt != "hi" => {
                let g = first_gloss(&h.glosses);
                if g.is_empty() { w } else { g }
            }
            _ => w,
        })
        .collect();
    let tgt_text = out.join(" ");
    Translation {
        translit: if has_devanagari(&tgt_text) { devanagari_to_roman(&tgt_text) } else { rt(&norm) },
        gloss: gloss(dict, &norm),
        src_text: norm,
        tgt_text,
        engine: "dictionary gloss (word-by-word)",
    }
}
