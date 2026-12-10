//! Deterministic grammar validation & repair, driven by the declarative laws in `packs/<lang>/laws.json`.
//! Same input always yields the same verdict, the same cited Law IDs, and the same repair.

use crate::pack::{LanguagePack, Lexeme, PackRegistry};
use crate::translit::{devanagari_to_roman, has_devanagari, roman_to_devanagari};
use std::collections::{HashMap, HashSet};

#[derive(Debug, Clone)]
pub struct Violation {
    pub law_id: String,
    pub found: String,
    pub expected: String,
    pub title: String,
    pub explanation: String,
    pub repair_note: String,
}

#[derive(Debug, Clone)]
pub struct Verdict {
    pub valid: bool,
    pub supported: bool,
    pub corrected: String,
    pub corrected_translit: String,
    pub violations: Vec<Violation>,
}

fn localize(pack: &LanguagePack, law_id: &str, ui: &str, vars: &[(&str, &str)]) -> (String, String, String) {
    let Some(law) = pack.law_by_id(law_id) else {
        return (law_id.to_string(), String::new(), String::new());
    };
    let loc = law
        .i18n
        .get(ui)
        .or_else(|| law.i18n.get(ui.split('-').next().unwrap_or("en")))
        .or_else(|| law.i18n.get("en"))
        .or_else(|| law.i18n.values().next());
    let Some(l) = loc else { return (law_id.to_string(), String::new(), String::new()) };
    let mut rep = if l.repair_template.is_empty() {
        "Replaced '{{found}}' with '{{expected}}'.".to_string()
    } else {
        l.repair_template.clone()
    };
    for (k, v) in vars {
        rep = rep.replace(&format!("{{{{{k}}}}}"), v);
    }
    (l.title.clone(), l.explanation.clone(), rep)
}

fn push(
    out: &mut Vec<Violation>,
    pack: &LanguagePack,
    id: &str,
    ui: &str,
    found: &str,
    expected: &str,
    extra: &[(&str, &str)],
) {
    let mut vars = vec![("found", found), ("expected", expected)];
    vars.extend_from_slice(extra);
    let (title, explanation, repair_note) = localize(pack, id, ui, &vars);
    out.push(Violation {
        law_id: id.to_string(),
        found: found.to_string(),
        expected: expected.to_string(),
        title,
        explanation,
        repair_note,
    });
}

pub fn validate(reg: &PackRegistry, text: &str, lang: &str, ui: &str) -> Verdict {
    let clean = text.trim().to_string();
    match (reg.languages.get(lang), lang) {
        (Some(p), "hi") => hindi(p, &clean, ui),
        (Some(p), "en") => english(p, &clean, ui),
        _ => Verdict { valid: true, supported: false, corrected: clean, corrected_translit: String::new(), violations: vec![] },
    }
}

fn split_punct<'a>(s: &'a str, set: &[char]) -> (&'a str, &'a str) {
    let body = s.trim_end_matches(|c| set.contains(&c)).trim_end();
    (body, &s[body.len()..])
}

// ---------------------------------------------------------------- HINDI
fn hindi(pack: &LanguagePack, text: &str, ui: &str) -> Verdict {
    let norm = if !has_devanagari(text) && text.chars().any(|c| c.is_alphabetic()) {
        roman_to_devanagari(text)
    } else {
        text.to_string()
    };
    let (body, punct) = split_punct(&norm, &['।', '?', '!', '.']);
    let mut tokens: Vec<String> = body.split_whitespace().map(String::from).collect();
    if tokens.is_empty() {
        return Verdict { valid: true, supported: true, corrected: norm.clone(), corrected_translit: String::new(), violations: vec![] };
    }

    let mut lex: HashMap<&str, &Lexeme> = HashMap::new();
    for l in &pack.lexicon {
        lex.entry(l.lemma.as_str()).or_insert(l);
    }
    let fusions: HashMap<(&str, &str), &str> = pack
        .morphology
        .fusions
        .iter()
        .map(|f| ((f.left_lemma.as_str(), f.right_lemma.as_str()), f.surface.as_str()))
        .collect();
    let empty = HashMap::new();
    let copula = pack.morphology.paradigms.get("copula_present").unwrap_or(&empty);
    let cop_forms: HashSet<&str> = copula.values().map(|s| s.as_str()).collect();
    let postp: HashSet<&str> = ["को", "ने", "में", "पर", "से", "का", "की", "के"].into_iter().collect();
    let stems: HashSet<String> = pack
        .lexicon
        .iter()
        .filter(|l| l.pos == "VERB")
        .filter_map(|l| l.features.get("stem").cloned())
        .collect();
    let find_part = |tok: &str| -> Option<(String, &'static str)> {
        for suf in ["ता", "ती", "ते"] {
            if let Some(stem) = tok.strip_suffix(suf) {
                if !stem.is_empty() && stems.contains(stem) {
                    return Some((stem.to_string(), suf));
                }
            }
        }
        None
    };
    let mut v: Vec<Violation> = Vec::new();

    // Phase 1A: pronoun + postposition fusion
    let mut fused = Vec::new();
    let mut i = 0;
    while i < tokens.len() {
        if i + 1 < tokens.len() {
            if let Some(s) = fusions.get(&(tokens[i].as_str(), tokens[i + 1].as_str())) {
                let found = format!("{} {}", tokens[i], tokens[i + 1]);
                push(&mut v, pack, "HI-CASE-001", ui, &found, s, &[]);
                fused.push(s.to_string());
                i += 2;
                continue;
            }
        }
        fused.push(tokens[i].clone());
        i += 1;
    }
    tokens = fused;

    // Phase 1B: oblique case for -आ masculine nouns before a postposition
    for idx in 0..tokens.len().saturating_sub(1) {
        let (tok, nxt) = (tokens[idx].clone(), tokens[idx + 1].clone());
        if let Some(l) = lex.get(tok.as_str()) {
            let aa = l.features.get("declension").map(|d| d == "m_aa_stem").unwrap_or(false);
            if l.pos == "NOUN" && aa && postp.contains(nxt.as_str()) {
                if let Some(stem) = tok.strip_suffix('ा') {
                    let exp = format!("{stem}े");
                    push(&mut v, pack, "HI-CASE-002", ui, &tok, &exp, &[]);
                    tokens[idx] = exp;
                }
            }
        }
    }

    // Subject detection
    let mut subj: Option<(String, HashMap<String, String>, usize)> = None;
    for (idx, tok) in tokens.iter().enumerate() {
        if tok == "क्या" && idx == 0 {
            continue;
        }
        if let Some(l) = lex.get(tok.as_str()) {
            if l.pos == "PRON" || l.pos == "NOUN" {
                subj = Some((tok.clone(), l.features.clone(), idx));
                break;
            }
        }
    }

    // Phase 2: negation directly before the verb
    if let Some(neg_idx) = tokens.iter().position(|t| t == "नहीं") {
        if let Some(vi) = tokens.iter().position(|t| find_part(t).is_some()) {
            if neg_idx + 1 != vi {
                let found = tokens.join(" ");
                tokens.remove(neg_idx);
                let vi = tokens.iter().position(|t| find_part(t).is_some()).unwrap_or(tokens.len());
                tokens.insert(vi, "नहीं".into());
                let exp = tokens.join(" ");
                push(&mut v, pack, "HI-NEG-001", ui, &found, &exp, &[]);
            }
        }
    }

    if let Some((stok, feats, _)) = &subj {
        if feats.get("case").map(|c| c.as_str()) != Some("dative") {
            // Phase 3A: copula agreement
            let p = feats.get("person").map(|s| s.as_str()).unwrap_or("3");
            let n = feats.get("number").map(|s| s.as_str()).unwrap_or("sg");
            let key = match feats.get("honorific") {
                Some(h) if !h.is_empty() => format!("{p}.{n}.{h}"),
                _ => format!("{p}.{n}"),
            };
            let expected = copula.get(&key).or_else(|| copula.get(&format!("{p}.{n}"))).cloned();
            if let Some(exp) = expected {
                for idx in 0..tokens.len() {
                    if cop_forms.contains(tokens[idx].as_str()) && tokens[idx] != exp {
                        let found = tokens[idx].clone();
                        push(&mut v, pack, "HI-AGR-001", ui, &found, &exp, &[("subject", stok)]);
                        tokens[idx] = exp.clone();
                    }
                }
            }
            // Phase 3B: habitual participle agreement
            let gender = feats.get("gender").map(|s| s.as_str()).unwrap_or("m");
            let hon = feats.get("honorific").map(|s| s.as_str()).unwrap_or("");
            let want = if gender == "f" {
                "ती"
            } else if n == "pl" || hon == "familiar" || hon == "formal" {
                "ते"
            } else {
                "ता"
            };
            for idx in 0..tokens.len() {
                if let Some((stem, suf)) = find_part(&tokens[idx]) {
                    if suf != want {
                        let found = tokens[idx].clone();
                        let exp = format!("{stem}{want}");
                        push(&mut v, pack, "HI-AGR-002", ui, &found, &exp, &[("subject", stok)]);
                        tokens[idx] = exp;
                    }
                }
            }
        }
    }

    // Phase 4: SOV — verb complex must be clause-final
    let subj_idx = subj.as_ref().map(|s| s.2);
    let vi = tokens.iter().position(|t| find_part(t).is_some() || t == "चाहिए");
    if let Some(vi) = vi {
        let after: Vec<String> = tokens
            .iter()
            .enumerate()
            .filter(|(i, t)| *i > vi && !cop_forms.contains(t.as_str()) && *t != "नहीं")
            .map(|(_, t)| t.clone())
            .collect();
        if !after.is_empty() {
            let found = tokens.join(" ");
            let si = subj_idx.filter(|s| *s < vi);
            let mut out: Vec<String> = Vec::new();
            if let Some(s) = si {
                out.extend(tokens[..=s].iter().cloned());
            }
            let start = si.map(|s| s + 1).unwrap_or(0);
            out.extend(tokens[start..vi].iter().filter(|t| *t != "नहीं").cloned());
            out.extend(after);
            if tokens.iter().any(|t| t == "नहीं") {
                out.push("नहीं".into());
            }
            out.push(tokens[vi].clone());
            out.extend(tokens.iter().filter(|t| cop_forms.contains(t.as_str())).cloned());
            tokens = out;
            let exp = tokens.join(" ");
            push(&mut v, pack, "HI-ORD-001", ui, &found, &exp, &[]);
        }
    }

    let corrected = format!("{}{}", tokens.join(" "), punct);
    Verdict {
        valid: v.is_empty(),
        supported: true,
        corrected_translit: devanagari_to_roman(&corrected),
        corrected,
        violations: v,
    }
}

// -------------------------------------------------------------- ENGLISH
fn keep_case(orig: &str, repl: &str) -> String {
    if orig.len() > 1 && orig.chars().all(|c| !c.is_lowercase()) {
        repl.to_uppercase()
    } else if orig.chars().next().map(|c| c.is_uppercase()).unwrap_or(false) {
        let mut c = repl.chars();
        c.next().map(|f| f.to_uppercase().collect::<String>() + c.as_str()).unwrap_or_default()
    } else {
        repl.to_string()
    }
}

fn english(pack: &LanguagePack, text: &str, ui: &str) -> Verdict {
    let (body, punct) = split_punct(text, &['?', '!', '.']);
    let mut t: Vec<String> = body.split_whitespace().map(String::from).collect();
    if t.is_empty() {
        return Verdict { valid: true, supported: true, corrected: text.into(), corrected_translit: String::new(), violations: vec![] };
    }
    let empty = HashMap::new();
    let par = |k: &str| pack.morphology.paradigms.get(k).unwrap_or(&empty);
    let (to_nom, to_acc, npi, be) = (par("pronoun_to_nom"), par("pronoun_to_acc"), par("npi_to_any"), par("be_present"));
    let vowel_exc: HashSet<&str> = pack.morphology.vowel_onset_exceptions.iter().map(|s| s.as_str()).collect();
    let cons_exc: HashSet<&str> = pack.morphology.consonant_onset_exceptions.iter().map(|s| s.as_str()).collect();

    let mut base: HashMap<String, String> = HashMap::new(); // base -> 3sg
    let mut third: HashMap<String, String> = HashMap::new(); // 3sg -> base
    let mut past: HashMap<String, String> = HashMap::new(); // past -> base
    for l in pack.lexicon.iter().filter(|l| l.pos == "VERB") {
        let b = l.lemma.to_lowercase();
        let s3 = l.features.get("3sg").cloned().unwrap_or_else(|| format!("{b}s"));
        third.insert(s3.to_lowercase(), b.clone());
        if let Some(p) = l.features.get("past") {
            past.insert(p.to_lowercase(), b.clone());
        }
        base.insert(b, s3);
    }
    let mut v: Vec<Violation> = Vec::new();

    // Phase 1A: pronoun case
    let first = t[0].to_lowercase();
    if let Some(e) = to_nom.get(&first) {
        let e = keep_case(&t[0], e);
        let f = t[0].clone();
        push(&mut v, pack, "EN-CASE-001", ui, &f, &e, &[]);
        t[0] = e;
    }
    for i in 1..t.len() {
        let low = t[i].to_lowercase();
        let prev = t[i - 1].to_lowercase();
        let after_verb_or_prep = base.contains_key(&prev)
            || third.contains_key(&prev)
            || past.contains_key(&prev)
            || ["to", "for", "with", "at", "from", "by", "about"].contains(&prev.as_str());
        if let Some(e) = to_acc.get(&low) {
            if after_verb_or_prep {
                let f = t[i].clone();
                push(&mut v, pack, "EN-CASE-001", ui, &f, e, &[]);
                t[i] = e.clone();
            }
        }
    }

    // Phase 1B: a / an by sound
    for i in 0..t.len().saturating_sub(1) {
        let low = t[i].to_lowercase();
        if low == "a" || low == "an" {
            let nxt: String = t[i + 1].to_lowercase().chars().filter(|c| c.is_ascii_lowercase()).collect();
            let Some(fc) = nxt.chars().next() else { continue };
            let vowel = if vowel_exc.contains(nxt.as_str()) {
                true
            } else if cons_exc.contains(nxt.as_str()) {
                false
            } else {
                "aeiou".contains(fc)
            };
            let want = if vowel { "an" } else { "a" };
            if low != want {
                let r = keep_case(&t[i], want);
                let f = t[i].clone();
                let nw = t[i + 1].clone();
                push(&mut v, pack, "EN-ART-001", ui, &f, &r, &[("next_word", &nw)]);
                t[i] = r;
            }
        }
    }

    let subj = t[0].to_lowercase();
    let key = match subj.as_str() {
        "i" => "1.sg",
        "you" => "2.pl",
        "we" => "1.pl",
        "they" => "3.pl",
        _ => "3.sg",
    };
    let third_sg = key == "3.sg";
    let do_set = ["do", "does", "did", "don't", "doesn't", "didn't"];

    // Phase 2A: do/does + bare infinitive
    for i in 0..t.len() {
        let low = t[i].to_lowercase();
        if !do_set.contains(&low.as_str()) {
            continue;
        }
        let neg = low.contains("n't");
        if !low.starts_with("did") {
            let want = match (third_sg, neg) {
                (true, true) => "doesn't",
                (true, false) => "does",
                (false, true) => "don't",
                (false, false) => "do",
            };
            if low != want {
                let r = keep_case(&t[i], want);
                let f = t[i].clone();
                push(&mut v, pack, "EN-AUX-001", ui, &f, &r, &[]);
                t[i] = r;
            }
        }
        for j in (i + 1)..(i + 3).min(t.len()) {
            let vl = t[j].to_lowercase();
            if vl == "not" {
                continue;
            }
            if let Some(b) = third.get(&vl).or_else(|| past.get(&vl)) {
                if &vl != b {
                    let f = t[j].clone();
                    push(&mut v, pack, "EN-AUX-001", ui, &f, b, &[]);
                    t[j] = b.clone();
                }
            }
            break;
        }
    }

    // Phase 2B: no double negation
    let negs = ["not", "never", "don't", "doesn't", "didn't", "isn't", "aren't", "wasn't", "weren't", "can't"];
    let mut seen_neg = false;
    for i in 0..t.len() {
        let low = t[i].to_lowercase();
        if negs.contains(&low.as_str()) {
            seen_neg = true;
        } else if seen_neg {
            if let Some(e) = npi.get(&low) {
                let f = t[i].clone();
                push(&mut v, pack, "EN-NEG-001", ui, &f, e, &[]);
                t[i] = e.clone();
            }
        }
    }

    // Phase 3A: be agreement
    if t.len() >= 2 && ["am", "is", "are"].contains(&t[1].to_lowercase().as_str()) {
        let want = be.get(key).cloned().unwrap_or_else(|| "is".into());
        if t[1].to_lowercase() != want {
            let f = t[1].clone();
            let s = t[0].clone();
            push(&mut v, pack, "EN-AGR-001", ui, &f, &want, &[("subject", &s)]);
            t[1] = want;
        }
    }

    // Phase 3B: 3rd-person -s
    let has_aux = t.iter().any(|x| {
        let l = x.to_lowercase();
        do_set.contains(&l.as_str()) || ["am", "is", "are", "will", "can"].contains(&l.as_str())
    });
    if !has_aux && t.len() >= 2 {
        let vl = t[1].to_lowercase();
        let s = t[0].clone();
        if third_sg && base.contains_key(&vl) {
            let e = base[&vl].clone();
            let f = t[1].clone();
            push(&mut v, pack, "EN-AGR-002", ui, &f, &e, &[("subject", &s)]);
            t[1] = e;
        } else if !third_sg && third.contains_key(&vl) {
            let e = third[&vl].clone();
            let f = t[1].clone();
            push(&mut v, pack, "EN-AGR-002", ui, &f, &e, &[("subject", &s)]);
            t[1] = e;
        }
    }

    // Phase 4: SVO (detect verb-final input)
    if t.len() >= 3 && !has_aux {
        let last = t[t.len() - 1].to_lowercase();
        let second = t[1].to_lowercase();
        let is_verb = |w: &str| base.contains_key(w) || third.contains_key(w);
        if is_verb(&last) && !is_verb(&second) {
            let found = t.join(" ");
            let mut vb = t.pop().unwrap();
            let l = vb.to_lowercase();
            if third_sg && base.contains_key(&l) {
                vb = base[&l].clone();
            } else if !third_sg && third.contains_key(&l) {
                vb = third[&l].clone();
            }
            t.insert(1, vb);
            let exp = t.join(" ");
            push(&mut v, pack, "EN-ORD-001", ui, &found, &exp, &[]);
        }
    }

    Verdict {
        valid: v.is_empty(),
        supported: true,
        corrected: format!("{}{}", t.join(" "), punct),
        corrected_translit: String::new(),
        violations: v,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::Path;

    fn reg() -> PackRegistry {
        PackRegistry::load_from(Path::new(env!("CARGO_MANIFEST_DIR")))
    }
    fn fix(text: &str, lang: &str) -> Verdict {
        validate(&reg(), text, lang, "en")
    }

    #[test]
    fn hindi_cases() {
        assert!(fix("मैं सेब खाता हूँ", "hi").valid);
        assert_eq!(fix("मैं को पानी चाहिए", "hi").corrected, "मुझे पानी चाहिए");
        assert_eq!(fix("लड़का को किताब दो", "hi").corrected, "लड़के को किताब दो");
        assert_eq!(fix("लड़की किताब पढ़ता है", "hi").corrected, "लड़की किताब पढ़ती है");
        assert_eq!(fix("मैं छात्र है", "hi").corrected, "मैं छात्र हूँ");
        assert_eq!(fix("मैं खाता हूँ सेब", "hi").corrected, "मैं सेब खाता हूँ");
        assert_eq!(fix("मैं खाता नहीं हूँ", "hi").corrected, "मैं नहीं खाता हूँ");
        assert_eq!(fix("main chhatra hai", "hi").corrected, "मैं छात्र हूँ");
    }

    #[test]
    fn hindi_law_text_is_localized() {
        let v = validate(&reg(), "लड़का को किताब दो", "hi", "hi");
        assert!(v.violations[0].title.contains("तिर्यक"));
    }

    #[test]
    fn english_cases() {
        assert_eq!(fix("Me am happy", "en").corrected, "I am happy");
        assert_eq!(fix("She likes I", "en").corrected, "She likes me");
        assert_eq!(fix("I eat a apple", "en").corrected, "I eat an apple");
        assert_eq!(fix("He don't likes a apple", "en").corrected, "He doesn't like an apple");
        assert_eq!(fix("I don't know nothing", "en").corrected, "I don't know anything");
        assert_eq!(fix("He eat an apple", "en").corrected, "He eats an apple");
        assert_eq!(fix("They is happy", "en").corrected, "They are happy");
        assert_eq!(fix("I an apple eat", "en").corrected, "I eat an apple");
        assert!(fix("He doesn't like an apple", "en").valid);
    }
}
