//! RAM-only ephemeral 1-use-key sessions. The pairing code is burned atomically on first successful join;
//! messages are AES-256-GCM with strictly monotonic per-direction sequence numbers (replay protection).

use aes_gcm::aead::{Aead, KeyInit, Payload};
use aes_gcm::{Aes256Gcm, Nonce};
use hkdf::Hkdf;
use rand::{Rng, RngCore};
use sha2::{Digest, Sha256};
use std::time::{Duration, Instant};

const ALPHABET: &[u8] = b"ABCDEFGHJKMNPQRSTVWXYZ23456789";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum State {
    Waiting,
    Active,
    Closed,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Role {
    Host,
    Guest,
}

#[derive(Debug, PartialEq, Eq)]
pub enum JoinError {
    Consumed,
    Expired,
    InvalidCode,
    Destroyed,
}

pub struct Session {
    pub session_id: String,
    pub state: State,
    expires: Instant,
    failures: u8,
    k_pair: Option<[u8; 32]>,
    k_session: Option<[u8; 32]>,
    host_seq: u64,
    guest_seq: u64,
    last_seen: [u64; 2],
}

fn digest(session_id: &str, code: &str) -> [u8; 32] {
    let mut h = Sha256::new();
    h.update(format!("{session_id}|{code}").as_bytes());
    h.finalize().into()
}

fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    a.len() == b.len() && a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

impl Session {
    /// Create a session. Returns (session, one_use_code `XXXX-XXXX`). Valid for 120 s.
    pub fn create() -> (Self, String) {
        let mut rng = rand::thread_rng();
        let raw: String = (0..8).map(|_| ALPHABET[rng.gen_range(0..ALPHABET.len())] as char).collect();
        let code = format!("{}-{}", &raw[..4], &raw[4..]);
        let mut sid = [0u8; 6];
        rng.fill_bytes(&mut sid);
        let session_id: String = sid.iter().map(|b| format!("{b:02x}")).collect();
        let k_pair = digest(&session_id, &code);
        (
            Self {
                session_id,
                state: State::Waiting,
                expires: Instant::now() + Duration::from_secs(120),
                failures: 0,
                k_pair: Some(k_pair),
                k_session: None,
                host_seq: 0,
                guest_seq: 0,
                last_seen: [0, 0],
            },
            code,
        )
    }

    /// Verify and permanently burn the pairing code.
    pub fn join(&mut self, code: &str) -> Result<(), JoinError> {
        if self.state != State::Waiting {
            return Err(JoinError::Consumed);
        }
        if Instant::now() > self.expires {
            self.close();
            return Err(JoinError::Expired);
        }
        let Some(k_pair) = self.k_pair else { return Err(JoinError::Consumed) };
        let cand = digest(&self.session_id, &code.trim().to_uppercase());
        if !ct_eq(&cand, &k_pair) {
            self.failures += 1;
            if self.failures >= 3 {
                self.close();
                return Err(JoinError::Destroyed);
            }
            return Err(JoinError::InvalidCode);
        }
        let mut nonce = [0u8; 16];
        rand::thread_rng().fill_bytes(&mut nonce);
        let mut salt = Sha256::new();
        salt.update(self.session_id.as_bytes());
        salt.update(nonce);
        let salt: [u8; 32] = salt.finalize().into();
        let mut ikm = k_pair.to_vec();
        ikm.extend_from_slice(&nonce);
        let hk = Hkdf::<Sha256>::new(Some(&salt), &ikm);
        let mut key = [0u8; 32];
        hk.expand(b"lingua-engine-ephemeral-session-v1", &mut key).expect("hkdf len");
        self.k_session = Some(key);
        self.k_pair = None; // burned forever
        self.state = State::Active;
        Ok(())
    }

    fn nonce_aad(&self, role: Role, seq: u64) -> ([u8; 12], Vec<u8>) {
        let mut n = [0u8; 12];
        n[..4].copy_from_slice(if role == Role::Host { b"H2G\0" } else { b"G2H\0" });
        n[4..].copy_from_slice(&seq.to_be_bytes());
        let aad = format!("{}|{}|{}", self.session_id, if role == Role::Host { "host" } else { "guest" }, seq);
        (n, aad.into_bytes())
    }

    pub fn encrypt(&mut self, role: Role, plaintext: &[u8]) -> Result<(u64, Vec<u8>), String> {
        let key = self.k_session.ok_or("session not active")?;
        let seq = match role {
            Role::Host => {
                self.host_seq += 1;
                self.host_seq
            }
            Role::Guest => {
                self.guest_seq += 1;
                self.guest_seq
            }
        };
        let (n, aad) = self.nonce_aad(role, seq);
        let ct = Aes256Gcm::new_from_slice(&key)
            .map_err(|e| e.to_string())?
            .encrypt(Nonce::from_slice(&n), Payload { msg: plaintext, aad: &aad })
            .map_err(|e| e.to_string())?;
        Ok((seq, ct))
    }

    /// Decrypt; rejects replayed/out-of-order sequence numbers.
    pub fn decrypt(&mut self, role: Role, seq: u64, ct: &[u8]) -> Result<Vec<u8>, String> {
        let key = self.k_session.ok_or("session not active")?;
        let slot = if role == Role::Host { 0 } else { 1 };
        if seq <= self.last_seen[slot] {
            return Err("replay rejected".into());
        }
        let (n, aad) = self.nonce_aad(role, seq);
        let pt = Aes256Gcm::new_from_slice(&key)
            .map_err(|e| e.to_string())?
            .decrypt(Nonce::from_slice(&n), Payload { msg: ct, aad: &aad })
            .map_err(|_| "authentication failed".to_string())?;
        self.last_seen[slot] = seq;
        Ok(pt)
    }

    pub fn close(&mut self) {
        self.state = State::Closed;
        self.k_pair = None;
        self.k_session = None;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn one_use_burn_and_roundtrip() {
        let (mut s, code) = Session::create();
        assert_eq!(s.join("AAAA-BBBB"), Err(JoinError::InvalidCode));
        assert_eq!(s.join(&code), Ok(()));
        assert_eq!(s.join(&code), Err(JoinError::Consumed));
        let (seq, ct) = s.encrypt(Role::Host, "नमस्ते".as_bytes()).unwrap();
        assert_eq!(s.decrypt(Role::Host, seq, &ct).unwrap(), "नमस्ते".as_bytes());
        assert!(s.decrypt(Role::Host, seq, &ct).is_err(), "replay must fail");
        s.close();
        assert!(s.encrypt(Role::Host, b"x").is_err());
    }

    #[test]
    fn three_bad_codes_destroy() {
        let (mut s, code) = Session::create();
        for _ in 0..2 {
            assert_eq!(s.join("ZZZZ-ZZZZ"), Err(JoinError::InvalidCode));
        }
        assert_eq!(s.join("ZZZZ-ZZZZ"), Err(JoinError::Destroyed));
        assert_eq!(s.join(&code), Err(JoinError::Consumed));
    }
}
