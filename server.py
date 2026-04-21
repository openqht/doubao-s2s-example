"""
Doubao Realtime Voice API - Web Demo Backend

FastAPI server acting as a relay between the browser and Volcengine's
binary WebSocket protocol.  Browser communicates via JSON + raw PCM;
server translates to/from Volcengine's custom binary frames.

Also exposes:
  - /translate  WebSocket: bridge to Doubao AST 2.0 (同声传译, protobuf)
  - /api/voice/*   REST    : MegaTTS voice-clone upload/list/status/delete
"""

import asyncio
import base64
import json
import logging
import os
import time
import uuid
from typing import Optional

import httpx
import websockets
from dotenv import load_dotenv
from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import ast_protocol as ast_proto
import voice_store
from protocol import (
    CONNECT_LEVEL_EVENTS,
    ClientEvent,
    MsgType,
    ParsedFrame,
    ServerEvent,
    build_audio_frame,
    build_event_frame,
    generate_connect_id,
    generate_session_id,
    parse_server_frame,
)

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
)
logger = logging.getLogger("doubao-s2s")

VOLCENGINE_WS_URL = "wss://openspeech.bytedance.com/api/v3/realtime/dialogue"
MEGA_TTS_UPLOAD_URL = "https://openspeech.bytedance.com/api/v1/mega_tts/audio/upload"
MEGA_TTS_STATUS_URL = "https://openspeech.bytedance.com/api/v1/mega_tts/status"
APP_ID = os.getenv("VOLCENGINE_APP_ID", "")
ACCESS_KEY = os.getenv("VOLCENGINE_ACCESS_KEY", "")
RESOURCE_ID = "volc.speech.dialog"
APP_KEY = "PlgvMymc7f3tQnJ6"

ICL_RESOURCE_IDS = {"1.0": "seed-icl-1.0", "2.0": "seed-icl-2.0"}

app = FastAPI(title="Doubao S2S Demo")
app.mount("/static", StaticFiles(directory="static"), name="static")

# Bust browser cache for static assets on every server restart.
_ASSET_VERSION = str(int(time.time()))


@app.middleware("http")
async def _no_cache_static(request, call_next):
    """Dev convenience: never cache /static/* so edits show up on refresh."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


@app.get("/")
async def index():
    """Serve index.html with a per-restart query string on asset URLs so
    browsers always pull fresh JS/CSS after a server restart."""
    with open("static/index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace("__ASSET_VERSION__", _ASSET_VERSION)
    return HTMLResponse(html)


@app.websocket("/ws")
async def ws_endpoint(browser_ws: WebSocket):
    await browser_ws.accept()
    logger.info("Browser WebSocket connected")

    connect_id = generate_connect_id()
    state = {"session_id": None, "active": False}
    volcengine_ws = None

    try:
        volcengine_ws = await _connect_volcengine(connect_id)
        await browser_ws.send_json({"type": "ready"})

        up = asyncio.create_task(_upstream(browser_ws, volcengine_ws, state))
        down = asyncio.create_task(_downstream(browser_ws, volcengine_ws, state))

        done, pending = await asyncio.wait(
            [up, down], return_when=asyncio.FIRST_COMPLETED
        )
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        for t in done:
            exc = t.exception()
            if exc is None:
                continue
            if isinstance(exc, (WebSocketDisconnect, websockets.exceptions.ConnectionClosed)):
                logger.info("Task ended by peer close: %r", exc)
            else:
                logger.error("Task exception: %r", exc, exc_info=exc)

    except Exception as e:
        logger.exception("ws_endpoint error")
        try:
            await browser_ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        await _cleanup(volcengine_ws, state)
        logger.info("Session cleanup done")


async def _connect_volcengine(connect_id: str):
    """Open WebSocket to Volcengine and complete the StartConnection handshake."""
    headers = {
        "X-Api-App-ID": APP_ID,
        "X-Api-Access-Key": ACCESS_KEY,
        "X-Api-Resource-Id": RESOURCE_ID,
        "X-Api-App-Key": APP_KEY,
        "X-Api-Connect-Id": connect_id,
    }
    ws = await websockets.connect(
        VOLCENGINE_WS_URL,
        additional_headers=headers,
        max_size=None,
    )
    logger.info("Volcengine WebSocket opened, sending StartConnection")

    frame = build_event_frame(ClientEvent.START_CONNECTION, {})
    await ws.send(frame)

    resp = await asyncio.wait_for(ws.recv(), timeout=10)
    parsed = parse_server_frame(resp)

    if parsed.event_id == ServerEvent.CONNECTION_STARTED:
        logger.info("Volcengine connection established")
        return ws

    error = ""
    if parsed.payload_dict:
        error = parsed.payload_dict.get("error", "")
    await ws.close()
    raise RuntimeError(f"Volcengine connection failed: {error}")


async def _cleanup(volcengine_ws, state: dict):
    if volcengine_ws is None:
        return
    try:
        if state.get("active") and state.get("session_id"):
            await volcengine_ws.send(
                build_event_frame(
                    ClientEvent.FINISH_SESSION, {}, session_id=state["session_id"]
                )
            )
        await volcengine_ws.send(build_event_frame(ClientEvent.FINISH_CONNECTION, {}))
        await volcengine_ws.close()
    except Exception:
        pass


# --------------- upstream (browser -> volcengine) ---------------


async def _upstream(browser_ws: WebSocket, volcengine_ws, state: dict):
    try:
        while True:
            msg = await browser_ws.receive()
            if msg["type"] == "websocket.disconnect":
                break

            if "text" in msg:
                data = json.loads(msg["text"])
                await _handle_browser_text(data, volcengine_ws, state)
            elif "bytes" in msg and msg["bytes"]:
                if state["active"] and state["session_id"]:
                    await volcengine_ws.send(
                        build_audio_frame(msg["bytes"], state["session_id"])
                    )
    except WebSocketDisconnect:
        logger.info("Browser disconnected (upstream)")
    except asyncio.CancelledError:
        pass


async def _handle_browser_text(data: dict, volcengine_ws, state: dict):
    t = data.get("type")

    if t == "start_session":
        sid = generate_session_id()
        state["session_id"] = sid
        payload = _build_session_payload(data.get("config", {}))
        await volcengine_ws.send(
            build_event_frame(ClientEvent.START_SESSION, payload, session_id=sid)
        )
        logger.info("StartSession sent  sid=%s", sid)

    elif t == "stop_session":
        if state["session_id"]:
            await volcengine_ws.send(
                build_event_frame(
                    ClientEvent.FINISH_SESSION, {}, session_id=state["session_id"]
                )
            )
            state["active"] = False
            logger.info("FinishSession sent")

    elif t == "text_query":
        if state["active"] and state["session_id"]:
            await volcengine_ws.send(
                build_event_frame(
                    ClientEvent.CHAT_TEXT_QUERY,
                    {"content": data.get("content", "")},
                    session_id=state["session_id"],
                )
            )

    elif t == "say_hello":
        if state["active"] and state["session_id"]:
            await volcengine_ws.send(
                build_event_frame(
                    ClientEvent.SAY_HELLO,
                    {"content": data.get("content", "")},
                    session_id=state["session_id"],
                )
            )

    elif t == "end_asr":
        if state["active"] and state["session_id"]:
            await volcengine_ws.send(
                build_event_frame(
                    ClientEvent.END_ASR, {}, session_id=state["session_id"]
                )
            )

    elif t == "chat_tts_text":
        if state["active"] and state["session_id"]:
            await volcengine_ws.send(
                build_event_frame(
                    ClientEvent.CHAT_TTS_TEXT,
                    {
                        "start": data.get("start", False),
                        "content": data.get("content", ""),
                        "end": data.get("end", False),
                    },
                    session_id=state["session_id"],
                )
            )


SC_SERIES_MODELS = {"SC", "2.2.0.0"}
TWO_OH_MODELS = {"1.2.1.1", "2.2.0.0"}


def _build_session_payload(config: dict) -> dict:
    """Construct the StartSession JSON payload.

    Different model versions expect different system-prompt and extra fields,
    per https://www.volcengine.com/docs/6561/1594356 :

      - O / O2.0 (1.2.1.1):  dialog.system_role / bot_name / speaking_style
      - SC / SC2.0 (2.2.0.0): dialog.character_manifest
      - speech_rate / loudness_rate : only for 2.0 models (O2.0, SC2.0)
      - enable_music                 : only for model == 1.2.1.1
    """
    model = config.get("model", "2.2.0.0")
    speaker = config.get("speaker", "saturn_zh_female_keainvsheng_tob")
    mode = config.get("mode", "full_duplex")
    system_prompt = (config.get("system_prompt") or "").strip()
    bot_name = (config.get("bot_name") or "").strip()
    speaking_style = (config.get("speaking_style") or "").strip()
    enable_music = bool(config.get("enable_music", False))
    speech_rate = config.get("speech_rate")
    loudness_rate = config.get("loudness_rate")

    is_sc = model in SC_SERIES_MODELS
    is_two_oh = model in TWO_OH_MODELS

    audio_config: dict = {
        "channel": 1,
        "format": "pcm_s16le",
        "sample_rate": 24000,
    }
    if is_two_oh:
        if isinstance(speech_rate, (int, float)):
            audio_config["speech_rate"] = int(speech_rate)
        if isinstance(loudness_rate, (int, float)):
            audio_config["loudness_rate"] = int(loudness_rate)

    payload: dict = {
        "tts": {
            "speaker": speaker,
            "audio_config": audio_config,
        },
        "dialog": {
            "extra": {
                "model": model,
            },
        },
    }

    if mode == "half_duplex":
        payload["dialog"]["extra"]["input_mod"] = "push_to_talk"

    if enable_music and model == "1.2.1.1":
        payload["dialog"]["extra"]["enable_music"] = True

    if system_prompt:
        if is_sc:
            payload["dialog"]["character_manifest"] = system_prompt
        else:
            payload["dialog"]["system_role"] = system_prompt

    if not is_sc:
        if bot_name:
            payload["dialog"]["bot_name"] = bot_name
        if speaking_style:
            payload["dialog"]["speaking_style"] = speaking_style

    return payload


# --------------- downstream (volcengine -> browser) ---------------


async def _downstream(browser_ws: WebSocket, volcengine_ws, state: dict):
    try:
        async for raw in volcengine_ws:
            if isinstance(raw, bytes):
                parsed = parse_server_frame(raw)
                await _relay_to_browser(parsed, browser_ws, state)
    except websockets.exceptions.ConnectionClosed:
        logger.info("Volcengine connection closed (downstream)")
    except WebSocketDisconnect:
        logger.info("Browser disconnected (downstream)")
    except asyncio.CancelledError:
        pass


async def _relay_to_browser(p: ParsedFrame, ws: WebSocket, state: dict):
    eid = p.event_id
    d = p.payload_dict or {}

    if eid == ServerEvent.SESSION_STARTED:
        state["active"] = True
        await ws.send_json({"type": "session_started", "dialog_id": d.get("dialog_id", "")})

    elif eid == ServerEvent.SESSION_FINISHED:
        state["active"] = False
        await ws.send_json({"type": "session_finished"})

    elif eid == ServerEvent.SESSION_FAILED:
        state["active"] = False
        await ws.send_json({"type": "error", "message": f"Session failed: {d.get('error', '')}"})

    elif eid == ServerEvent.ASR_INFO:
        await ws.send_json({"type": "asr_info", "question_id": d.get("question_id", "")})

    elif eid == ServerEvent.ASR_RESPONSE:
        for r in d.get("results", []):
            await ws.send_json({
                "type": "asr_text",
                "text": r.get("text", ""),
                "is_interim": r.get("is_interim", False),
            })

    elif eid == ServerEvent.ASR_ENDED:
        await ws.send_json({"type": "asr_ended"})

    elif eid == ServerEvent.TTS_SENTENCE_START:
        await ws.send_json({
            "type": "tts_start",
            "text": d.get("text", ""),
            "tts_type": d.get("tts_type", ""),
        })

    elif eid == ServerEvent.TTS_RESPONSE:
        if p.payload:
            await ws.send_bytes(p.payload)

    elif eid == ServerEvent.TTS_SENTENCE_END:
        await ws.send_json({"type": "tts_sentence_end"})

    elif eid == ServerEvent.TTS_ENDED:
        await ws.send_json({"type": "tts_ended"})

    elif eid == ServerEvent.CHAT_RESPONSE:
        await ws.send_json({
            "type": "chat_text",
            "content": d.get("content", ""),
            "question_id": d.get("question_id", ""),
            "reply_id": d.get("reply_id", ""),
        })

    elif eid == ServerEvent.CHAT_ENDED:
        await ws.send_json({
            "type": "chat_ended",
            "question_id": d.get("question_id", ""),
            "reply_id": d.get("reply_id", ""),
        })

    elif eid == ServerEvent.CHAT_TEXT_QUERY_CONFIRMED:
        await ws.send_json({"type": "text_query_confirmed", "question_id": d.get("question_id", "")})

    elif eid == ServerEvent.USAGE_RESPONSE:
        await ws.send_json({"type": "usage", "usage": d.get("usage", {})})

    elif eid == ServerEvent.DIALOG_COMMON_ERROR:
        await ws.send_json({"type": "error", "message": d.get("message", "Unknown error")})

    elif p.msg_type == MsgType.ERROR:
        await ws.send_json({
            "type": "error",
            "message": d.get("error", "Unknown error"),
            "code": p.error_code,
        })


# ============================================================================
#  AST 2.0  (同声传译)  — Protobuf WebSocket bridge
# ============================================================================


@app.websocket("/translate")
async def ws_translate(browser_ws: WebSocket):
    await browser_ws.accept()
    logger.info("Browser WebSocket connected (translate)")

    state = {
        "session_id": "",
        "connection_id": ast_proto.generate_id(),
        "sequence": 0,
        "active": False,
    }
    ast_ws = None

    try:
        ast_ws = await _connect_ast()
        await browser_ws.send_json({"type": "ready"})

        up = asyncio.create_task(_translate_upstream(browser_ws, ast_ws, state))
        down = asyncio.create_task(_translate_downstream(browser_ws, ast_ws, state))

        done, pending = await asyncio.wait(
            [up, down], return_when=asyncio.FIRST_COMPLETED
        )
        for t in pending:
            t.cancel()
        for t in done:
            if t.exception():
                logger.error("translate task exception: %s", t.exception())

    except Exception as e:
        logger.exception("ws_translate error")
        try:
            await browser_ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        await _translate_cleanup(ast_ws, state)
        logger.info("Translate cleanup done")


async def _connect_ast():
    headers = {
        "X-Api-App-Key": APP_ID,
        "X-Api-Access-Key": ACCESS_KEY,
        "X-Api-Resource-Id": ast_proto.AST_RESOURCE_ID,
        "X-Api-Connect-Id": ast_proto.generate_id(),
    }
    return await websockets.connect(
        ast_proto.AST_WS_URL,
        additional_headers=headers,
        max_size=None,
    )


async def _translate_cleanup(ast_ws, state: dict):
    if ast_ws is None:
        return
    try:
        if state.get("active") and state.get("session_id"):
            state["sequence"] += 1
            await ast_ws.send(
                ast_proto.build_finish_session(
                    session_id=state["session_id"],
                    connection_id=state["connection_id"],
                    sequence=state["sequence"],
                )
            )
        await ast_ws.close()
    except Exception:
        pass


async def _translate_upstream(browser_ws: WebSocket, ast_ws, state: dict):
    try:
        while True:
            msg = await browser_ws.receive()
            if msg["type"] == "websocket.disconnect":
                break

            if "text" in msg:
                await _handle_translate_text(json.loads(msg["text"]), ast_ws, state)
            elif "bytes" in msg and msg["bytes"]:
                if state["active"] and state["session_id"]:
                    state["sequence"] += 1
                    await ast_ws.send(
                        ast_proto.build_task_request(
                            msg["bytes"],
                            session_id=state["session_id"],
                            connection_id=state["connection_id"],
                            sequence=state["sequence"],
                        )
                    )
    except WebSocketDisconnect:
        logger.info("Browser disconnected (translate upstream)")
    except asyncio.CancelledError:
        pass


async def _handle_translate_text(data: dict, ast_ws, state: dict):
    t = data.get("type")
    cfg = data.get("config", {}) or {}

    if t == "start_session":
        sid = ast_proto.generate_id()
        state["session_id"] = sid
        state["sequence"] = 0
        mode = cfg.get("ast_mode", "s2s")
        target_format = cfg.get("target_format", "pcm")
        # PCM @16kHz returns 16-bit int (matches our browser player)
        target_rate = int(cfg.get("target_rate", 16000 if target_format == "pcm" else 24000))

        frame = ast_proto.build_start_session(
            app_key=APP_ID,
            session_id=sid,
            connection_id=state["connection_id"],
            sequence=state["sequence"],
            mode=mode,
            source_language=cfg.get("source_language", "zh"),
            target_language=cfg.get("target_language", "en"),
            speaker_id=cfg.get("speaker_id", "") or "",
            target_format=target_format,
            target_rate=target_rate,
        )
        await ast_ws.send(frame)
        logger.info(
            "AST StartSession  sid=%s  %s→%s  mode=%s",
            sid, cfg.get("source_language"), cfg.get("target_language"), mode,
        )

    elif t == "stop_session":
        if state["session_id"]:
            state["sequence"] += 1
            await ast_ws.send(
                ast_proto.build_finish_session(
                    session_id=state["session_id"],
                    connection_id=state["connection_id"],
                    sequence=state["sequence"],
                )
            )
            state["active"] = False


async def _translate_downstream(browser_ws: WebSocket, ast_ws, state: dict):
    try:
        async for raw in ast_ws:
            if not isinstance(raw, (bytes, bytearray)):
                continue
            try:
                p = ast_proto.parse_server_frame(bytes(raw))
            except Exception as e:
                logger.exception("parse ast frame failed: %s", e)
                continue

            if ast_proto.is_error_status(p.status_code) and p.status_code:
                state["active"] = False
                await browser_ws.send_json({
                    "type": "error",
                    "message": p.message or f"AST error code {p.status_code}",
                    "code": p.status_code,
                })
                continue

            eid = p.event_id

            if eid == ast_proto.AstEvent.SESSION_STARTED:
                state["active"] = True
                await browser_ws.send_json({"type": "session_started", "session_id": p.session_id})

            elif eid == ast_proto.AstEvent.SESSION_FINISHED:
                state["active"] = False
                await browser_ws.send_json({"type": "session_finished"})

            elif eid == ast_proto.AstEvent.SESSION_FAILED:
                state["active"] = False
                await browser_ws.send_json({
                    "type": "error",
                    "message": p.message or "AST session failed",
                })

            elif eid == ast_proto.AstEvent.SOURCE_SUBTITLE_START:
                await browser_ws.send_json({"type": "source_start"})
            elif eid == ast_proto.AstEvent.SOURCE_SUBTITLE_RESPONSE:
                await browser_ws.send_json({"type": "source_text", "text": p.text, "final": False})
            elif eid == ast_proto.AstEvent.SOURCE_SUBTITLE_END:
                await browser_ws.send_json({"type": "source_text", "text": p.text, "final": True})

            elif eid == ast_proto.AstEvent.TRANSLATION_SUBTITLE_START:
                await browser_ws.send_json({"type": "translation_start"})
            elif eid == ast_proto.AstEvent.TRANSLATION_SUBTITLE_RESPONSE:
                await browser_ws.send_json({"type": "translation_text", "text": p.text, "final": False})
            elif eid == ast_proto.AstEvent.TRANSLATION_SUBTITLE_END:
                await browser_ws.send_json({"type": "translation_text", "text": p.text, "final": True})

            elif eid == ast_proto.AstEvent.TTS_SENTENCE_START:
                await browser_ws.send_json({"type": "tts_start"})
            elif eid == ast_proto.AstEvent.TTS_RESPONSE:
                if p.audio:
                    await browser_ws.send_bytes(p.audio)
            elif eid == ast_proto.AstEvent.TTS_SENTENCE_END:
                await browser_ws.send_json({"type": "tts_sentence_end"})
            elif eid == ast_proto.AstEvent.TTS_ENDED:
                await browser_ws.send_json({"type": "tts_ended"})

            elif eid == ast_proto.AstEvent.AUDIO_MUTED:
                await browser_ws.send_json({"type": "audio_muted"})

            elif eid == ast_proto.AstEvent.USAGE_RESPONSE:
                pass

    except websockets.exceptions.ConnectionClosed:
        logger.info("AST connection closed (downstream)")
    except asyncio.CancelledError:
        pass


# ============================================================================
#  MegaTTS voice-clone REST endpoints
# ============================================================================


def _icl_resource_id(icl_version: str) -> str:
    if icl_version not in ICL_RESOURCE_IDS:
        raise HTTPException(status_code=400, detail=f"invalid icl_version: {icl_version}")
    return ICL_RESOURCE_IDS[icl_version]


def _auth_check() -> None:
    if not APP_ID or not ACCESS_KEY:
        raise HTTPException(
            status_code=500,
            detail="VOLCENGINE_APP_ID / VOLCENGINE_ACCESS_KEY not configured on server",
        )


def _guess_audio_format(filename: str, content_type: str) -> str:
    name = (filename or "").lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if ext in ("wav", "mp3", "ogg", "m4a", "aac", "pcm"):
        return ext
    mapping = {
        "audio/wav": "wav", "audio/x-wav": "wav",
        "audio/mpeg": "mp3", "audio/mp3": "mp3",
        "audio/ogg": "ogg",
        "audio/mp4": "m4a", "audio/x-m4a": "m4a",
        "audio/aac": "aac",
    }
    return mapping.get(content_type, "wav")


@app.get("/api/voice/list")
async def voice_list():
    return {"items": voice_store.list_all()}


@app.post("/api/voice/upload")
async def voice_upload(
    file: UploadFile = File(...),
    speaker_id: str = Form(...),
    text: str = Form(""),
    icl_version: str = Form("2.0"),
    model_type: int = Form(5),
    label: str = Form(""),
):
    _auth_check()
    resource_id = _icl_resource_id(icl_version)
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="empty audio file")
    if len(audio_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="audio file must be <= 10 MB")

    audio_format = _guess_audio_format(file.filename or "", file.content_type or "")

    audio_entry = {
        "audio_bytes": base64.b64encode(audio_bytes).decode("ascii"),
        "audio_format": audio_format,
    }
    if text.strip():
        audio_entry["text"] = text.strip()

    payload = {
        "appid": APP_ID,
        "speaker_id": speaker_id,
        "audios": [audio_entry],
        "source": 2,
        "model_type": model_type,
    }

    headers = {
        "Authorization": f"Bearer;{ACCESS_KEY}",
        "Resource-Id": resource_id,
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            r = await client.post(MEGA_TTS_UPLOAD_URL, json=payload, headers=headers)
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"upstream error: {e}") from e

    upstream_json: dict = {}
    try:
        upstream_json = r.json()
    except ValueError:
        upstream_json = {"raw": r.text}

    if r.status_code >= 400:
        return JSONResponse(
            status_code=r.status_code,
            content={"ok": False, "upstream": upstream_json},
        )

    voice_store.upsert({
        "speaker_id": speaker_id,
        "label": label or speaker_id,
        "icl_version": icl_version,
        "resource_id": resource_id,
        "model_type": model_type,
        "status_code": 1,
        "status": "Training",
        "status_message": str(upstream_json.get("BaseResp", {}).get("StatusMessage", "")),
        "reference_text": text.strip() or None,
        "audio_format": audio_format,
    })

    return {"ok": True, "upstream": upstream_json, "items": voice_store.list_all()}


@app.post("/api/voice/refresh")
async def voice_refresh(speaker_id: Optional[str] = Form(None)):
    _auth_check()
    items = voice_store.list_all()
    targets = [it for it in items if not speaker_id or it.get("speaker_id") == speaker_id]

    async with httpx.AsyncClient(timeout=30.0) as client:
        for it in targets:
            sid = it.get("speaker_id")
            resource = it.get("resource_id") or _icl_resource_id(it.get("icl_version", "2.0"))
            try:
                r = await client.post(
                    MEGA_TTS_STATUS_URL,
                    json={"appid": APP_ID, "speaker_id": sid},
                    headers={
                        "Authorization": f"Bearer;{ACCESS_KEY}",
                        "Resource-Id": resource,
                        "Content-Type": "application/json",
                    },
                )
                body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            except (httpx.HTTPError, ValueError):
                body = {}
            status_code = int(body.get("status", 0))
            msg = body.get("BaseResp", {}).get("StatusMessage", "") if isinstance(body, dict) else ""
            voice_store.update_status(sid, status_code, msg)

    return {"ok": True, "items": voice_store.list_all()}


@app.delete("/api/voice/{speaker_id}")
async def voice_delete(speaker_id: str):
    items = voice_store.delete(speaker_id)
    return {"ok": True, "items": items}
