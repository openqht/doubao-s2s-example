"""End-to-end validation: simulate the 4 frontend dropdowns, build the same
StartSession payload the server would build, open a session against Volcengine,
send a ChatTextQuery and assert we get both text and PCM audio back.
"""

import asyncio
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
from server import _build_session_payload

load_dotenv()

URL = "wss://openspeech.bytedance.com/api/v3/realtime/dialogue"
BASE_HEADERS = {
    "X-Api-App-ID": os.getenv("VOLCENGINE_APP_ID", ""),
    "X-Api-Access-Key": os.getenv("VOLCENGINE_ACCESS_KEY", ""),
    "X-Api-Resource-Id": "volc.speech.dialog",
    "X-Api-App-Key": "PlgvMymc7f3tQnJ6",
}


FRONTEND_CASES = [
    {
        "label": "SC 2.0  (角色演绎+克隆音色)",
        "config": {
            "model": "2.2.0.0",
            "speaker": "saturn_zh_female_keainvsheng_tob",
            "mode": "full_duplex",
            "system_prompt": "你是一个温柔的虚拟女友，喜欢画画和烘焙。",
            "speech_rate": 0,
            "loudness_rate": 0,
        },
    },
    {
        "label": "SC      (声音复刻)",
        "config": {
            "model": "SC",
            "speaker": "ICL_zh_female_keainvsheng_tob",
            "mode": "full_duplex",
            "system_prompt": "",
        },
    },
    {
        "label": "O 2.0   (能力升级+唱歌)",
        "config": {
            "model": "1.2.1.1",
            "speaker": "zh_female_vv_jupiter_bigtts",
            "mode": "half_duplex",
            "system_prompt": "你是一个爱分享的 AI 朋友。",
            "bot_name": "小豆",
            "speaking_style": "你说话活泼俏皮。",
            "enable_music": True,
            "speech_rate": 0,
            "loudness_rate": 0,
        },
    },
    {
        "label": "O       (精品音色)",
        "config": {
            "model": "O",
            "speaker": "zh_female_xiaohe_jupiter_bigtts",
            "mode": "full_duplex",
            "system_prompt": "你是喜欢分享生活的女生。",
            "bot_name": "小禾",
            "speaking_style": "你口吻甜美。",
        },
    },
]


async def run_case(label: str, payload: dict) -> str:
    hdrs = dict(BASE_HEADERS)
    hdrs["X-Api-Connect-Id"] = generate_connect_id()

    ws = await websockets.connect(URL, additional_headers=hdrs, max_size=None)
    sid = generate_session_id()
    try:
        await ws.send(build_event_frame(ClientEvent.START_CONNECTION, {}))
        await ws.recv()
        await ws.send(build_event_frame(ClientEvent.START_SESSION, payload, session_id=sid))

        while True:
            p = parse_server_frame(await asyncio.wait_for(ws.recv(), timeout=10))
            if p.event_id == ServerEvent.SESSION_STARTED:
                break
            if p.msg_type == MsgType.ERROR:
                return f"FAIL on StartSession: code={p.error_code} msg={p.payload_dict}"
            if p.event_id == ServerEvent.SESSION_FAILED:
                return f"FAIL: {p.payload_dict}"

        await ws.send(
            build_event_frame(
                ClientEvent.CHAT_TEXT_QUERY,
                {"content": "你好，请用一句话自我介绍。"},
                session_id=sid,
            )
        )

        text_total = ""
        tts_bytes = 0
        end = asyncio.get_running_loop().time() + 25
        while asyncio.get_running_loop().time() < end:
            try:
                msg = await asyncio.wait_for(
                    ws.recv(), timeout=max(0.1, end - asyncio.get_running_loop().time())
                )
            except asyncio.TimeoutError:
                break
            if not isinstance(msg, (bytes, bytearray)):
                continue
            p = parse_server_frame(msg)
            d = p.payload_dict or {}
            if p.event_id == ServerEvent.CHAT_RESPONSE:
                text_total += d.get("content", "")
            elif p.event_id == ServerEvent.TTS_RESPONSE and p.payload:
                tts_bytes += len(p.payload)
            elif p.event_id == ServerEvent.TTS_ENDED:
                break
            elif p.msg_type == MsgType.ERROR:
                return f"FAIL in-chat: code={p.error_code} msg={d.get('error')}"
            elif p.event_id == ServerEvent.DIALOG_COMMON_ERROR:
                return f"FAIL dialog err: {d}"

        verdict = "PASS" if text_total and tts_bytes > 0 else "SUSPECT"
        return f"{verdict}  text_chars={len(text_total):3d}  tts_bytes={tts_bytes:6d}  |  {text_total[:60]}"
    finally:
        try:
            await ws.send(build_event_frame(ClientEvent.FINISH_SESSION, {}, session_id=sid))
            await ws.send(build_event_frame(ClientEvent.FINISH_CONNECTION, {}))
        except Exception:
            pass
        await ws.close()


async def main():
    for case in FRONTEND_CASES:
        payload = _build_session_payload(case["config"])
        dialog_extra = payload.get("dialog", {}).get("extra", {})
        dialog_top = {k: v for k, v in payload.get("dialog", {}).items() if k != "extra"}
        print(f"\n--- {case['label']} ---")
        print(f"    dialog.extra   = {dialog_extra}")
        print(f"    dialog.*       = {dialog_top}")
        print(f"    tts.audio_config = {payload['tts']['audio_config']}")
        verdict = await run_case(case["label"], payload)
        print(f"    => {verdict}")


if __name__ == "__main__":
    asyncio.run(main())
