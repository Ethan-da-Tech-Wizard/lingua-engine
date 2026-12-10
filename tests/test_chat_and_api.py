"""Ephemeral 1-use key chat crypto & FastAPI endpoint tests."""

from fastapi.testclient import TestClient

from lingua_engine.chat_crypto import EphemeralChatManager
from lingua_engine.server import app

client = TestClient(app)


def test_ephemeral_one_use_key_atomic_burn_and_encryption():
    mgr = EphemeralChatManager()
    info = mgr.create_session(host_lang="en")
    sid = info["session_id"]
    code = info["one_use_code"]

    # Wrong code fails
    ok, reason, _ = mgr.join_session(sid, "AAAA-BBBB", guest_lang="hi")
    assert not ok
    assert reason == "INVALID_CODE"

    # First valid join succeeds and permanently burns the key
    ok, reason, sess = mgr.join_session(sid, code, guest_lang="hi")
    assert ok
    assert reason == "PAIRED"
    assert sess is not None

    # Second join with the EXACT same code is rejected forever
    ok2, reason2, _ = mgr.join_session(sid, code, guest_lang="hi")
    assert not ok2
    assert reason2 == "PAIRING_CODE_CONSUMED"

    # AES-256-GCM message encrypt/decrypt round-trip
    env = sess.encrypt_message("host", {"text": "Hello", "tgt_text": "नमस्ते"})
    pt = sess.decrypt_message(env)
    assert pt["tgt_text"] == "नमस्ते"

    # Closing wipes keys
    assert mgr.close_session(sid) is True
    assert mgr.get_session(sid) is None


def test_api_endpoints_offline():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    r_course = client.get("/api/courses/en-to-hi-crash-60")
    assert r_course.status_code == 200
    assert "For English Speakers Learning Hindi" in r_course.json()["title"]
    assert len(r_course.json()["modules"]) == 6

    r_laws = client.get("/api/laws/hi")
    assert r_laws.status_code == 200
    assert len(r_laws.json()["laws"]) >= 6

    r_val = client.post("/api/grammar/validate", json={"text": "मैं खाता हूँ सेब", "lang": "hi", "ui_lang": "en"})
    assert r_val.status_code == 200
    assert r_val.json()["corrected"] == "मैं सेब खाता हूँ"

    r_tr = client.post("/api/translate", json={"text": "I need water", "src_lang": "en", "tgt_lang": "hi"})
    assert r_tr.status_code == 200
    assert r_tr.json()["tgt_text"] == "मुझे पानी चाहिए"
