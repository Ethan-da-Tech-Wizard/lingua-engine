//! Language-agnostic pack loader for `packs/<lang>/` and `packs/courses/*.json`.

use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Manifest {
    pub id: String,
    pub name: HashMap<String, String>,
    pub scripts: Vec<String>,
    #[serde(rename = "defaultScript")]
    pub default_script: String,
    pub direction: String,
    #[serde(rename = "canonicalOrder")]
    pub canonical_order: String,
    #[serde(rename = "adpositionType")]
    pub adposition_type: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct LexemeExample {
    pub text: String,
    #[serde(default)]
    pub roman: String,
    #[serde(default)]
    pub translation: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Lexeme {
    pub id: String,
    pub lemma: String,
    #[serde(default)]
    pub translit: HashMap<String, String>,
    pub pos: String,
    #[serde(default)]
    pub concepts: Vec<String>,
    #[serde(default)]
    pub features: HashMap<String, String>,
    #[serde(default)]
    pub glosses: HashMap<String, String>,
    #[serde(default)]
    pub examples: Vec<LexemeExample>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct FusionRule {
    #[serde(rename = "leftLemma")]
    pub left_lemma: String,
    #[serde(rename = "rightLemma")]
    pub right_lemma: String,
    pub surface: String,
    pub case: String,
}

#[derive(Debug, Clone, Default, Deserialize, Serialize)]
pub struct Morphology {
    #[serde(default)]
    pub fusions: Vec<FusionRule>,
    #[serde(default)]
    pub paradigms: HashMap<String, HashMap<String, String>>,
    #[serde(default)]
    pub vowel_onset_exceptions: Vec<String>,
    #[serde(default)]
    pub consonant_onset_exceptions: Vec<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct LawI18n {
    pub title: String,
    pub explanation: String,
    #[serde(rename = "repairTemplate", default)]
    pub repair_template: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct LawExample {
    pub invalid: String,
    pub valid: String,
    #[serde(default)]
    pub translit: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct GrammarLaw {
    #[serde(rename = "lawId")]
    pub law_id: String,
    pub lang: String,
    pub category: String,
    pub phase: u8,
    pub severity: String,
    pub i18n: HashMap<String, LawI18n>,
    #[serde(default)]
    pub examples: Vec<LawExample>,
}

#[derive(Debug, Clone)]
pub struct LanguagePack {
    pub code: String,
    pub manifest: Manifest,
    pub lexicon: Vec<Lexeme>,
    pub morphology: Morphology,
    pub laws: Vec<GrammarLaw>,
}

impl LanguagePack {
    pub fn law_by_id(&self, id: &str) -> Option<&GrammarLaw> {
        self.laws.iter().find(|l| l.law_id == id)
    }
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct CourseExample {
    pub target: String,
    pub translit: String,
    pub literal: String,
    pub natural: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct CourseDrill {
    #[serde(rename = "type")]
    pub kind: String,
    pub prompt: String,
    pub expected_target: String,
    #[serde(default)]
    pub accepted_roman: Vec<String>,
    #[serde(default)]
    pub tiles: Vec<String>,
    #[serde(default)]
    pub hint: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct CourseModule {
    pub id: String,
    pub index: usize,
    pub title: String,
    pub duration_min: u32,
    pub pattern_formula: String,
    pub key_points: Vec<String>,
    pub examples: Vec<CourseExample>,
    pub drills: Vec<CourseDrill>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct CoursePack {
    pub id: String,
    pub learner_lang: String,
    pub target_lang: String,
    pub title: String,
    pub subtitle: String,
    pub duration_min: u32,
    pub modules: Vec<CourseModule>,
}

#[derive(Debug, Clone)]
pub struct PackRegistry {
    pub languages: HashMap<String, LanguagePack>,
    pub courses: Vec<CoursePack>,
}

impl PackRegistry {
    pub fn load_from(root: &Path) -> Self {
        let packs_dir = root.join("packs");
        let mut languages = HashMap::new();
        let mut courses = Vec::new();

        if let Ok(entries) = fs::read_dir(&packs_dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                if !path.is_dir() || path.file_name().and_then(|s| s.to_str()) == Some("courses") {
                    continue;
                }
                let manifest_path = path.join("manifest.json");
                if !manifest_path.exists() {
                    continue;
                }
                if let Ok(manifest_txt) = fs::read_to_string(&manifest_path) {
                    if let Ok(manifest) = serde_json::from_str::<Manifest>(&manifest_txt) {
                        let code = manifest.id.clone();
                        let lexicon: Vec<Lexeme> = fs::read_to_string(path.join("lexicon.json"))
                            .ok()
                            .and_then(|s| serde_json::from_str(&s).ok())
                            .unwrap_or_default();
                        let morphology: Morphology = fs::read_to_string(path.join("morphology.json"))
                            .ok()
                            .and_then(|s| serde_json::from_str(&s).ok())
                            .unwrap_or_default();
                        let laws: Vec<GrammarLaw> = fs::read_to_string(path.join("laws.json"))
                            .ok()
                            .and_then(|s| serde_json::from_str(&s).ok())
                            .unwrap_or_default();
                        languages.insert(
                            code.clone(),
                            LanguagePack {
                                code,
                                manifest,
                                lexicon,
                                morphology,
                                laws,
                            },
                        );
                    }
                }
            }
        }

        let courses_dir = packs_dir.join("courses");
        if let Ok(entries) = fs::read_dir(&courses_dir) {
            let mut files: Vec<PathBuf> = entries
                .flatten()
                .map(|e| e.path())
                .filter(|p| p.extension().and_then(|s| s.to_str()) == Some("json"))
                .collect();
            files.sort();
            for f in files {
                if let Ok(txt) = fs::read_to_string(&f) {
                    if let Ok(c) = serde_json::from_str::<CoursePack>(&txt) {
                        courses.push(c);
                    }
                }
            }
        }

        Self { languages, courses }
    }
}
