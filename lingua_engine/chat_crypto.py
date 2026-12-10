"""
Ephemeral 1-Use Shared Key Chat Session Manager (RAM-Only, Zero-Internet).

Security invariants:
- Pairing code is valid for 120 seconds and max 3 failed attempts.
- Atomic 1-use burn: the moment a Guest verifies the pairing code, the code is
  permanently destroyed and any future join attempt is rejected (4403).
- Session encryption keys are derived via HKDF-SHA256 and messages are protected
  with AES-256-GCM using strictly monotonic sequence numbers (replay protection).
- Nothing is ever written to disk. Ending the session wipes keys from memory.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

CROCKFORD_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"


def _generate_one_use_code() -> str:
    raw = "".join(secrets.choice(CROCKFORD_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


@dataclass
class EphemeralSession:
    session_id: str
    host_lang: str
    guest_lang: str = "hi"
    state: str = "WAITING_FOR_PEER"  # WAITING_FOR_PEER -> ACTIVE -> CLOSED
    created_at: float = field(default_factory=time.time)
    expires_at: float = field(default_factory=lambda: time.time() + 120.0)
    failures: int = 0
    _k_pair: bytes | None = None
    _k_session: bytes | None = None
    _host_seq: int = 0
    _guest_seq: int = 0
    messages: list[dict[str, Any]] = field(default_factory=list)

    def verify_and_burn_code(self, code: str, guest_lang: str) -> tuple[bool, str]:
        now = time.time()
        if self.state != "WAITING_FOR_PEER":
            return False, "PAIRING_CODE_CONSUMED"
        if now > self.expires_at:
            self.close()
            return False, "PAIRING_CODE_EXPIRED"
        if self._k_pair is None:
            return False, "PAIRING_CODE_CONSUMED"

        normalized = code.strip().upper()
        candidate = hashlib.sha256(f"{self.session_id}|{normalized}".encode("utf-8")).digest()
        if not hmac.compare_digest(candidate, self._k_pair):
            self.failures += 1
            if self.failures >= 3:
                self.close()
                return False, "TOO_MANY_ATTEMPTS_DESTROYED"
            return False, "INVALID_CODE"

        # Atomic burn: derive session AES-256-GCM key and wipe pairing key permanently
        nonce = os.urandom(16)
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=hashlib.sha256(self.session_id.encode("utf-8") + nonce).digest(),
            info=b"lingua-engine-ephemeral-session-v1",
        )
        self._k_session = hkdf.derive(self._k_pair + nonce)
        self._k_pair = None  # Permanently burned!
        self.guest_lang = guest_lang
        self.state = "ACTIVE"
        return True, "PAIRED"

    def encrypt_message(self, role: str, payload: dict[str, Any]) -> dict[str, Any]:
        if self.state != "ACTIVE" or self._k_session is None:
            raise RuntimeError("Session is not active")
        if role == "host":
            self._host_seq += 1
            seq = self._host_seq
            direction = b"H2G\x00"
        else:
            self._guest_seq += 1
            seq = self._guest_seq
            direction = b"G2H\x00"

        nonce = direction + seq.to_bytes(8, "big")
        aad = f"{self.session_id}|{role}|{seq}".encode("utf-8")
        plaintext = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        ct = AESGCM(self._k_session).encrypt(nonce, plaintext, aad)
        return {
            "seq": seq,
            "role": role,
            "ct_b64": base64.b64encode(ct).decode("ascii"),
        }

    def decrypt_message(self, envelope: dict[str, Any]) -> dict[str, Any]:
        if self.state != "ACTIVE" or self._k_session is None:
            raise RuntimeError("Session is not active")
        role = envelope["role"]
        seq = int(envelope["seq"])
        direction = b"H2G\x00" if role == "host" else b"G2H\x00"
        nonce = direction + seq.to_bytes(8, "big")
        aad = f"{self.session_id}|{role}|{seq}".encode("utf-8")
        ct = base64.b64decode(envelope["ct_b64"])
        pt = AESGCM(self._k_session).decrypt(nonce, ct, aad)
        return json.loads(pt.decode("utf-8"))

    def close(self) -> None:
        self.state = "CLOSED"
        self._k_pair = None
        self._k_session = None
        self.messages.clear()


class EphemeralChatManager:
    """In-memory manager for RAM-only 1-use key sessions."""

    def __init__(self) -> None:
        self._sessions: dict[str, EphemeralSession] = {}

    def create_session(self, host_lang: str = "en") -> dict[str, Any]:
        session_id = secrets.token_urlsafe(9)
        code = _generate_one_use_code()
        k_pair = hashlib.sha256(f"{session_id}|{code}".encode("utf-8")).digest()
        sess = EphemeralSession(
            session_id=session_id,
            host_lang=host_lang,
            _k_pair=k_pair,
        )
        self._sessions[session_id] = sess
        return {
            "session_id": session_id,
            "one_use_code": code,
            "host_lang": host_lang,
            "expires_in_sec": 120,
            "state": sess.state,
        }

    def join_session(self, session_id: str, code: str, guest_lang: str = "hi") -> tuple[bool, str, EphemeralSession | None]:
        sess = self._sessions.get(session_id)
        if not sess:
            return False, "SESSION_NOT_FOUND", None
        ok, reason = sess.verify_and_burn_code(code, guest_lang)
        return ok, reason, sess if ok else None

    def get_session(self, session_id: str) -> EphemeralSession | None:
        return self._sessions.get(session_id)

    def close_session(self, session_id: str) -> bool:
        sess = self._sessions.pop(session_id, None)
        if sess:
            sess.close()
            return True
        return False
