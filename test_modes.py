"""Test script: verify each (model, speaker) combination against Volcengine Realtime API.

Directly connects to Volcengine (no browser/server), sends StartConnection + StartSession,
and reports whether SessionStarted / SessionFailed / Error is returned.
"""

import asyncio
import json
import os
import sys

import websockets
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from protocol import (
    ClientEvent,
    MsgType,
    ServerEvent,
    build_event_frame,
    generate_connect_id,
    generate_session_id,
    parse_server_frame,
)

load_dotenv()

URL = "wss://openspeech.bytedance.com/api/v3/realtime/dialogue"
HEADERS_TEMPLATE = {
    "X-Api-App-ID": os.getenv("VOLCENGINE_APP_ID", ""),
    "X-Api-Access-Key": os.getenv("VOLCENGINE_ACCESS_KEY", ""),
    "X-Api-Resource-Id": "volc.speech.dialog",
    "X-Api-App-Key": "PlgvMymc7f3tQnJ6",
}

# 4 combinations currently used by the frontend
CASES = [
    ("SC 2.0 (角色演绎+克隆音色)",  "2.2.0.0", "saturn_zh_female_keainvsheng_tob"),
    ("SC   (声音复刻)",              "SC",       "ICL_zh_female_keainvsheng_tob"),
    ("O 2.0 (能力升级+唱歌)",        "1.2.1.0", "zh_female_vv_jupiter_bigtts"),
    ("O    (精品音色)",              "O",        "zh_female_vv_jupiter_bigtts"),
    # Extra: what the doc says should actually be used
    ("[doc] O2.0 enum value",        "1.2.1.1", "zh_female_vv_jupiter_bigtts"),
]


async def test_one(label: str, model: str, speaker: str) -> str:
    hdrs = dict(HEADERS_TEMPLATE)
    hdrs["X-Api-Connect-Id"] = generate_connect_id()
    try:
        ws = await asyncio.wait_for(
            websockets.connect(URL, additional_headers=hdrs, max_size=None), timeout=10
        )
    except Exception as e:
        return f"CONNECT_FAIL: {e}"

    try:
        await ws.send(build_event_frame(ClientEvent.START_CONNECTION, {}))
        resp = await asyncio.wait_for(ws.recv(), timeout=10)
        parsed = parse_server_frame(resp)
        if parsed.event_id != ServerEvent.CONNECTION_STARTED:
            return f"CONN_NOT_STARTED: eid={parsed.event_id} payload={parsed.payload_dict}"

        sid = generate_session_id()
        payload = {
            "tts": {
                "speaker": speaker,
                "audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 24000},
            },
            "dialog": {"extra": {"model": model}},
        }
        await ws.send(build_event_frame(ClientEvent.START_SESSION, payload, session_id=sid))

        # Wait for SessionStarted / SessionFailed / Error (up to 10 s).
        deadline = 10.0
        loop = asyncio.get_running_loop()
        end = loop.time() + deadline
        verdict = "TIMEOUT (no response in 10s)"
        while loop.time() < end:
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=max(0.1, end - loop.time()))
            except asyncio.TimeoutError:
                break
            if not isinstance(msg, (bytes, bytearray)):
                continue
            p = parse_server_frame(msg)
            d = p.payload_dict or {}
            if p.msg_type == MsgType.ERROR:
                verdict = f"ERROR code={p.error_code} msg={d.get('error')}"
                break
            if p.event_id == ServerEvent.SESSION_STARTED:
                verdict = f"OK  SessionStarted dialog_id={d.get('dialog_id','')[:8]}"
                break
            if p.event_id == ServerEvent.SESSION_FAILED:
                verdict = f"SESSION_FAILED: {d.get('error')}"
                break
            if p.event_id == ServerEvent.DIALOG_COMMON_ERROR:
                verdict = f"DIALOG_ERROR: {d}"
                break
        try:
            await ws.send(build_event_frame(ClientEvent.FINISH_SESSION, {}, session_id=sid))
            await ws.send(build_event_frame(ClientEvent.FINISH_CONNECTION, {}))
        except Exception:
            pass
        return verdict
    finally:
        try:
            await ws.close()
        except Exception:
            pass


async def main():
    for label, model, speaker in CASES:
        verdict = await test_one(label, model, speaker)
        print(f"{label:38s}  model={model:<9s}  speaker={speaker:<40s}  -> {verdict}")


if __name__ == "__main__":
    asyncio.run(main())
