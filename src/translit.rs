//! Pure-Rust deterministic bidirectional Devanagari <-> Hinglish phonetic IME.

pub fn has_devanagari(text: &str) -> bool {
    text.chars().any(|c| ('\u{0900}'..='\u{097F}').contains(&c))
}

fn hinglish_override(word: &str) -> Option<&'static str> {
    match word {
        "namaste" => Some("नमस्ते"),
        "namaskar" => Some("नमस्कार"),
        "dhanyavaad" | "dhanyawad" | "dhanyavad" => Some("धन्यवाद"),
        "shukriya" => Some("शुक्रिया"),
        "kripaya" => Some("कृपया"),
        "main" => Some("मैं"),
        "mein" => Some("में"),
        "hoon" | "hun" => Some("हूँ"),
        "hai" => Some("है"),
        "hain" => Some("हैं"),
        "ho" => Some("हो"),
        "tum" => Some("तुम"),
        "aap" => Some("आप"),
        "aapka" | "apka" => Some("आपका"),
        "aapki" => Some("आपकी"),
        "aapke" => Some("आपके"),
        "hum" => Some("हम"),
        "yah" | "yeh" => Some("यह"),
        "vah" | "woh" => Some("वह"),
        "ve" => Some("वे"),
        "mujhe" => Some("मुझे"),
        "maine" => Some("मैंने"),
        "usne" => Some("उसने"),
        "use" => Some("उसे"),
        "tumhein" => Some("तुम्हें"),
        "paani" | "pani" => Some("पानी"),
        "chaay" | "chai" => Some("चाय"),
        "naam" => Some("नाम"),
        "theek" | "thik" => Some("ठीक"),
        "achha" | "accha" => Some("अच्छा"),
        "khush" => Some("खुश"),
        "taiyaar" | "taiyar" => Some("तैयार"),
        "nahin" | "nahi" => Some("नहीं"),
        "haan" | "han" => Some("हाँ"),
        "kya" => Some("क्या"),
        "kahaan" | "kahan" => Some("कहाँ"),
        "kaise" => Some("कैसे"),
        "kaisa" => Some("कैसा"),
        "kaisi" => Some("कैसी"),
        "kaun" => Some("कौन"),
        "kyon" | "kyun" => Some("क्यों"),
        "kab" => Some("कब"),
        "kitna" => Some("कितना"),
        "kitne" => Some("कितने"),
        "chahiye" | "chahie" => Some("चाहिए"),
        "madad" => Some("मदद"),
        "bazaar" | "bazar" => Some("बाज़ार"),
        "chhatra" | "chatra" => Some("छात्र"),
        "kitaab" | "kitab" => Some("किताब"),
        "ladka" => Some("लड़का"),
        "ladke" => Some("लड़के"),
        "ladki" => Some("लड़की"),
        "seb" => Some("सेब"),
        "ghar" => Some("घर"),
        "dost" => Some("दोस्त"),
        "hindi" => Some("हिंदी"),
        "kamra" => Some("कमरा"),
        "kamre" => Some("कमरे"),
        "khaata" | "khata" => Some("खाता"),
        "khaati" => Some("खाती"),
        "khaate" => Some("खाते"),
        "khaana" | "khana" => Some("खाना"),
        "peeta" | "pita" => Some("पीता"),
        "peeti" => Some("पीती"),
        "peete" => Some("पीते"),
        "padhta" => Some("पढ़ता"),
        "padhti" => Some("पढ़ती"),
        "padhte" => Some("पढ़ते"),
        "bolta" => Some("बोलता"),
        "bolti" => Some("बोलती"),
        "bolte" => Some("बोलते"),
        "seekhta" => Some("सीखता"),
        "seekhti" => Some("सीखती"),
        "seekhte" => Some("सीखते"),
        "raha" => Some("रहा"),
        "rahi" => Some("रही"),
        "rahe" => Some("रहे"),
        "tha" => Some("था"),
        "thi" => Some("थी"),
        "the" => Some("थे"),
        "kal" => Some("कल"),
        "aaj" => Some("आज"),
        "phir" => Some("फिर"),
        "milenge" => Some("मिलेंगे"),
        "jaaunga" | "jaunga" => Some("जाऊँगा"),
        "ko" => Some("को"),
        "ne" => Some("ने"),
        "par" => Some("पर"),
        "se" => Some("से"),
        "ka" => Some("का"),
        "ki" => Some("की"),
        "ke" => Some("के"),
        "do" => Some("दो"),
        _ => None,
    }
}

const CONSONANTS: &[(&str, &str)] = &[
    ("ksh", "क्ष"), ("gya", "ज्ञ"), ("tr", "त्र"),
    ("chh", "छ"), ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"),
    ("th", "थ"), ("dh", "ध"), ("ph", "फ"), ("bh", "भ"), ("sh", "श"),
    ("k", "क"), ("g", "ग"), ("j", "ज"), ("t", "त"), ("d", "द"),
    ("n", "न"), ("p", "प"), ("f", "फ"), ("b", "ब"), ("m", "म"),
    ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"),
    ("s", "स"), ("h", "ह"), ("z", "ज़"), ("q", "क़"),
];

const MATRAS: &[(&str, &str)] = &[
    ("aa", "ा"), ("ii", "ी"), ("ee", "ी"), ("uu", "ू"), ("oo", "ू"),
    ("ai", "ै"), ("au", "ौ"),
    ("a", ""), ("i", "ि"), ("u", "ु"), ("e", "े"), ("o", "ो"),
];

const INDEP_VOWELS: &[(&str, &str)] = &[
    ("aa", "आ"), ("ii", "ई"), ("ee", "ई"), ("uu", "ऊ"), ("oo", "ऊ"),
    ("ai", "ऐ"), ("au", "औ"), ("ri", "ऋ"),
    ("a", "अ"), ("i", "इ"), ("u", "उ"), ("e", "ए"), ("o", "ओ"),
];

fn roman_word_to_deva(word: &str) -> String {
    let low = word.to_ascii_lowercase();
    if let Some(hit) = hinglish_override(&low) {
        return hit.to_string();
    }

    let bytes = low.as_bytes();
    let mut out = String::new();
    let mut i = 0;
    while i < bytes.len() {
        let rest = &low[i..];
        if let Some((rom, deva)) = CONSONANTS.iter().find(|(r, _)| rest.starts_with(r)) {
            i += rom.len();
            let after = &low[i..];
            if let Some((vrom, matra)) = MATRAS.iter().find(|(v, _)| after.starts_with(v)) {
                out.push_str(deva);
                out.push_str(matra);
                i += vrom.len();
            } else {
                out.push_str(deva);
                if i < bytes.len() && bytes[i].is_ascii_alphabetic() {
                    out.push('्');
                }
            }
            continue;
        }
        if let Some((vrom, deva)) = INDEP_VOWELS.iter().find(|(v, _)| rest.starts_with(v)) {
            out.push_str(deva);
            i += vrom.len();
            continue;
        }
        if let Some(ch) = rest.chars().next() {
            out.push(ch);
            i += ch.len_utf8();
        } else {
            break;
        }
    }
    out
}

pub fn roman_to_devanagari(text: &str) -> String {
    let mut out = String::new();
    let mut word = String::new();
    for ch in text.chars() {
        if ch.is_ascii_alphabetic() {
            word.push(ch);
        } else {
            if !word.is_empty() {
                out.push_str(&roman_word_to_deva(&word));
                word.clear();
            }
            out.push(ch);
        }
    }
    if !word.is_empty() {
        out.push_str(&roman_word_to_deva(&word));
    }
    out
}

fn deva_reverse_override(tok: &str) -> Option<&'static str> {
    match tok {
        "मैं" => Some("main"),
        "में" => Some("mein"),
        "हूँ" => Some("hoon"),
        "है" => Some("hai"),
        "हैं" => Some("hain"),
        "हो" => Some("ho"),
        "यह" => Some("yah"),
        "वह" => Some("vah"),
        "वे" => Some("ve"),
        "नहीं" => Some("nahin"),
        "कहाँ" => Some("kahaan"),
        "चाहिए" => Some("chahiye"),
        "मुझे" => Some("mujhe"),
        "नमस्ते" => Some("namaste"),
        "धन्यवाद" => Some("dhanyavaad"),
        "पानी" => Some("paani"),
        "चाय" => Some("chaay"),
        "ठीक" => Some("theek"),
        "अच्छा" => Some("achha"),
        "किताब" => Some("kitaab"),
        "लड़का" => Some("ladka"),
        "लड़के" => Some("ladke"),
        "लड़की" => Some("ladki"),
        "छात्र" => Some("chhatra"),
        "सेब" => Some("seb"),
        "बाज़ार" => Some("bazaar"),
        "क्या" => Some("kya"),
        _ => None,
    }
}

fn deva_cons(c: char) -> Option<&'static str> {
    match c {
        'क' => Some("k"), 'ख' => Some("kh"), 'ग' => Some("g"), 'घ' => Some("gh"), 'ङ' => Some("ng"),
        'च' => Some("ch"), 'छ' => Some("chh"), 'ज' => Some("j"), 'झ' => Some("jh"), 'ञ' => Some("ny"),
        'ट' | 'त' => Some("t"), 'ठ' | 'थ' => Some("th"), 'ड' | 'द' => Some("d"), 'ढ' | 'ध' => Some("dh"), 'ण' | 'न' => Some("n"),
        'प' => Some("p"), 'फ' => Some("ph"), 'ब' => Some("b"), 'भ' => Some("bh"), 'म' => Some("m"),
        'य' => Some("y"), 'र' => Some("r"), 'ल' => Some("l"), 'व' => Some("v"), 'श' | 'ष' => Some("sh"),
        'स' => Some("s"), 'ह' => Some("h"),
        _ => None,
    }
}

fn deva_vowel(c: char) -> Option<&'static str> {
    match c {
        'अ' => Some("a"), 'आ' => Some("aa"), 'इ' => Some("i"), 'ई' => Some("ee"),
        'उ' => Some("u"), 'ऊ' => Some("oo"), 'ऋ' => Some("ri"),
        'ए' => Some("e"), 'ऐ' => Some("ai"), 'ओ' => Some("o"), 'औ' => Some("au"),
        _ => None,
    }
}

fn deva_matra(c: char) -> Option<&'static str> {
    match c {
        'ा' => Some("aa"), 'ि' => Some("i"), 'ी' => Some("ee"),
        'ु' => Some("u"), 'ू' => Some("oo"), 'ृ' => Some("ri"),
        'े' => Some("e"), 'ै' => Some("ai"), 'ो' => Some("o"), 'ौ' => Some("au"),
        _ => None,
    }
}

pub fn devanagari_to_roman(text: &str) -> String {
    text.split_whitespace()
        .map(|tok| {
            let trimmed = tok.trim_end_matches(|c| matches!(c, '।' | '.' | '?' | '!'));
            let punct = &tok[trimmed.len()..];
            let punct_out = if punct == "।" { "." } else { punct };
            if let Some(hit) = deva_reverse_override(trimmed) {
                return format!("{hit}{punct_out}");
            }
            if !has_devanagari(trimmed) {
                return tok.to_string();
            }
            let chars: Vec<char> = trimmed.chars().collect();
            let mut buf = String::new();
            let mut i = 0;
            while i < chars.len() {
                let c = chars[i];
                if let Some(v) = deva_vowel(c) {
                    buf.push_str(v);
                } else if let Some(base) = deva_cons(c) {
                    let mut idx = i;
                    let mut out_base = base;
                    if idx + 1 < chars.len() && chars[idx + 1] == '़' {
                        out_base = match c {
                            'ज' => "z",
                            'फ' => "f",
                            'क' => "q",
                            'ड' => "d",
                            'ढ' => "dh",
                            _ => base,
                        };
                        idx += 1;
                    }
                    let nxt = chars.get(idx + 1).copied();
                    if nxt == Some('्') {
                        buf.push_str(out_base);
                        i = idx + 2;
                        continue;
                    } else if let Some(m) = nxt.and_then(deva_matra) {
                        buf.push_str(out_base);
                        buf.push_str(m);
                        i = idx + 2;
                        continue;
                    } else if idx + 1 == chars.len() {
                        buf.push_str(out_base);
                    } else {
                        buf.push_str(out_base);
                        buf.push('a');
                    }
                    i = idx + 1;
                    continue;
                } else if matches!(c, 'ं' | 'ँ') {
                    buf.push('n');
                } else if c == 'ः' {
                    buf.push('h');
                } else if c != '़' {
                    buf.push(c);
                }
                i += 1;
            }
            format!("{buf}{punct_out}")
        })
        .collect::<Vec<_>>()
        .join(" ")
}
