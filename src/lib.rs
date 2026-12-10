//! lingua-engine core: offline, language-agnostic packs, dictionary, grammar, translation, ephemeral chat crypto.
pub mod crypto;
pub mod dictionary;
pub mod grammar;
pub mod pack;
pub mod translate;
pub mod translit;

use std::path::PathBuf;

/// Locate the project root (directory containing `packs/`): env override, cwd, then exe-relative.
pub fn find_root() -> PathBuf {
    if let Ok(p) = std::env::var("LINGUA_ROOT") {
        return PathBuf::from(p);
    }
    let mut candidates = vec![std::env::current_dir().unwrap_or_default()];
    if let Ok(exe) = std::env::current_exe() {
        let mut d = exe.parent().map(|p| p.to_path_buf());
        for _ in 0..4 {
            if let Some(x) = d {
                candidates.push(x.clone());
                d = x.parent().map(|p| p.to_path_buf());
            } else {
                break;
            }
        }
    }
    candidates
        .into_iter()
        .find(|c| c.join("packs").is_dir())
        .unwrap_or_else(|| PathBuf::from("."))
}
