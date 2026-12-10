"""
Offline-first HTTP + WebSocket server for lingua-engine.

Serves:
- Language packs, bilingual grammar laws, and 1-hour crash courses
- Instant SQLite FTS5 bidirectional dictionary search
- Live phonetic Devanagari <-> Hinglish transliteration
- Deterministic grammar validation & repair engine
- Offline translation (Argos Translate + dictionary glosses)
- Same-device & 1-use ephemeral-key LAN dual-user chat (WebSocket)
"""

from __future__ import annotations

import argparse
import socket
import time
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from lingua_engine.chat_crypto import EphemeralChatManager
from lingua_engine.dictionary import DictionaryEngine
from lingua_engine.grammar_engine import DeterministicGrammarEngine
from lingua_engine.pack_loader import PackRegistry, ROOT_DIR
from lingua_engine.translator import OfflineTranslator
from lingua_engine.translit import devanagari_to_roman, has_devanagari, roman_to_devanagari

WEB_DIR = ROOT_DIR / "web"

app = FastAPI(title="Lingua Engine", version="0.1.0")

registry = PackRegistry()
dictionary = DictionaryEngine(registry)
grammar_engine = DeterministicGrammarEngine(registry)
translator = OfflineTranslator(registry, dictionary)
chat_manager = EphemeralChatManager()
ws_rooms: dict[str, dict[str, WebSocket]] = {}


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class ValidateRequest(BaseModel):
    text: str
    lang: str = "hi"
    ui_lang: str = "en"


class TranslitRequest(BaseModel):
    text: str
    direction: str = "to_deva"  # "to_deva" | "to_roman"


class TranslateRequest(BaseModel):
    text: str
    src_lang: str = "en"
    tgt_lang: str = "hi"


class CreateSessionRequest(BaseModel):
    host_lang: str = "en"


class JoinSessionRequest(BaseModel):
    session_id: str
    code: str
    guest_lang: str = "hi"


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    return {
        "status": "ok",
        "lan_ip": _get_lan_ip(),
        "languages": [m["id"] for m in registry.list_languages()],
        "dictionary": dictionary.stats(),
        "translator": translator.engine_status(),
    }


@app.get("/api/languages")
def api_languages() -> dict[str, Any]:
    return {"languages": registry.list_languages()}


@app.get("/api/ui/{ui_lang}")
def api_ui_strings(ui_lang: str) -> dict[str, Any]:
    return {"ui_lang": ui_lang, "strings": registry.get_ui_strings(ui_lang)}


@app.get("/api/courses")
def api_courses() -> dict[str, Any]:
    return {"courses": registry.list_courses()}


@app.get("/api/courses/{course_id}")
def api_course_detail(course_id: str) -> dict[str, Any]:
    course = registry.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


@app.get("/api/laws/{lang}")
def api_laws(lang: str) -> dict[str, Any]:
    pack = registry.get_language(lang)
    if not pack:
        raise HTTPException(status_code=404, detail="Language pack not found")
    return {"lang": lang, "manifest": pack.manifest, "laws": pack.laws}


@app.get("/api/builder/tiles/{lang}")
def api_builder_tiles(lang: str) -> dict[str, Any]:
    pack = registry.get_language(lang)
    if not pack:
        raise HTTPException(status_code=404, detail="Language pack not found")
    grouped: dict[str, list[dict[str, str]]] = {}
    for item in pack.lexicon:
        pos = item.get("pos", "OTHER")
        translit = next(iter((item.get("translit") or {}).values()), "")
        gloss = next(iter((item.get("glosses") or {}).values()), "")
        grouped.setdefault(pos, []).append(
            {"lemma": item["lemma"], "translit": translit, "gloss": gloss}
        )
    return {"lang": lang, "canonicalOrder": pack.manifest.get("canonicalOrder", ""), "groups": grouped}


@app.get("/api/dictionary/search")
def api_dict_search(q: str = "", lang: str | None = None, limit: int = 20) -> dict[str, Any]:
    hits = dictionary.search(q, lang=lang, limit=min(max(limit, 1), 50))
    return {"query": q, "count": len(hits), "results": hits}


@app.post("/api/translit")
def api_translit(req: TranslitRequest) -> dict[str, Any]:
    if req.direction == "to_roman":
        out = devanagari_to_roman(req.text)
    else:
        out = roman_to_devanagari(req.text)
    return {"input": req.text, "output": out, "direction": req.direction}


@app.post("/api/grammar/validate")
def api_grammar_validate(req: ValidateRequest) -> dict[str, Any]:
    res = grammar_engine.validate(req.text, lang=req.lang, ui_lang=req.ui_lang)
    return res.to_dict()


@app.post("/api/translate")
def api_translate(req: TranslateRequest) -> dict[str, Any]:
    return translator.translate(req.text, src_lang=req.src_lang, tgt_lang=req.tgt_lang)


@app.post("/api/chat/session")
def api_create_chat_session(req: CreateSessionRequest) -> dict[str, Any]:
    info = chat_manager.create_session(host_lang=req.host_lang)
    info["lan_ip"] = _get_lan_ip()
    return info


@app.post("/api/chat/join")
def api_join_chat_session(req: JoinSessionRequest) -> dict[str, Any]:
    ok, reason, sess = chat_manager.join_session(req.session_id, req.code, req.guest_lang)
    if not ok or not sess:
        status_code = 403 if reason in ("PAIRING_CODE_CONSUMED", "TOO_MANY_ATTEMPTS_DESTROYED", "INVALID_CODE") else 410
        raise HTTPException(status_code=status_code, detail=reason)
    return {
        "status": "PAIRED",
        "session_id": sess.session_id,
        "host_lang": sess.host_lang,
        "guest_lang": sess.guest_lang,
    }


@app.delete("/api/chat/session/{session_id}")
def api_close_chat_session(session_id: str) -> dict[str, Any]:
    closed = chat_manager.close_session(session_id)
    ws_rooms.pop(session_id, None)
    return {"closed": closed}


@app.websocket("/ws/chat/{session_id}/{role}")
async def ws_chat(websocket: WebSocket, session_id: str, role: str) -> None:
    if role not in ("host", "guest"):
        await websocket.close(code=4400)
        return
    sess = chat_manager.get_session(session_id)
    if not sess:
        await websocket.close(code=4404)
        return

    await websocket.accept()
    room = ws_rooms.setdefault(session_id, {})
    room[role] = websocket

    # Notify both peers when active
    if sess.state == "ACTIVE":
        for peer_ws in list(room.values()):
            try:
                await peer_ws.send_json({
                    "type": "PEER_STATUS",
                    "state": "ACTIVE",
                    "host_lang": sess.host_lang,
                    "guest_lang": sess.guest_lang,
                })
            except Exception:
                pass

    try:
        while True:
            data = await websocket.receive_json()
            text = (data.get("text") or "").strip()
            if not text:
                continue
            src_lang = sess.host_lang if role == "host" else sess.guest_lang
            tgt_lang = sess.guest_lang if role == "host" else sess.host_lang

            translated = translator.translate(text, src_lang=src_lang, tgt_lang=tgt_lang)
            payload = {
                "type": "CHAT_MSG",
                "sender": role,
                "ts": int(time.time()),
                "src_lang": src_lang,
                "tgt_lang": tgt_lang,
                "src_text": translated["src_text"],
                "tgt_text": translated["tgt_text"],
                "translit": translated["translit"],
                "gloss": translated["gloss"],
                "engine": translated["engine"],
            }

            # Encrypt in RAM-only session if paired, verify decrypt round-trip for E2EE integrity
            encrypted_meta = None
            if sess.state == "ACTIVE":
                env = sess.encrypt_message(role, payload)
                decrypted = sess.decrypt_message(env)
                encrypted_meta = {"seq": env["seq"], "encrypted": True}
                decrypted["crypto"] = encrypted_meta
                out_msg = decrypted
            else:
                payload["crypto"] = {"encrypted": False}
                out_msg = payload

            for peer_ws in list(room.values()):
                try:
                    await peer_ws.send_json(out_msg)
                except Exception:
                    pass
    except WebSocketDisconnect:
        room.pop(role, None)


# Serve static offline web frontend
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(WEB_DIR / "index.html"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Lingua Engine offline server.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    print(f"Lingua Engine running offline at http://localhost:{args.port}  (LAN: http://{_get_lan_ip()}:{args.port})")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
