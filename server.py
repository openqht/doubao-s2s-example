"""
Doubao Realtime Voice API - Web Demo Backend

FastAPI server acting as a relay between the browser and Volcengine's
binary WebSocket protocol.  Browser communicates via JSON + raw PCM;
server translates to/from Volcengine's custom binary frames.
"""

import asyncio
import json
import logging
import os
import time
import uuid

import websockets
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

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
APP_ID = os.getenv("VOLCENGINE_APP_ID", "")
ACCESS_KEY = os.getenv("VOLCENGINE_ACCESS_KEY", "")
RESOURCE_ID = "volc.speech.dialog"
APP_KEY = "PlgvMymc7f3tQnJ6"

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
        for t in done:
            if t.exception():
                logger.error("Task exception: %s", t.exception())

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
