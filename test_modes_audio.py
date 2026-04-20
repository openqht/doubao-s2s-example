"""Follow-up: why did model=SC and model=1.2.1.0 return 0 TTS bytes?"""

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

load_dotenv()

URL = "wss://openspeech.bytedance.com/api/v3/realtime/dialogue"
BASE_HEADERS = {
    "X-Api-App-ID": os.getenv("VOLCENGINE_APP_ID", ""),
    "X-Api-Access-Key": os.getenv("VOLCENGINE_ACCESS_KEY", ""),
    "X-Api-Resource-Id": "volc.speech.dialog",
    "X-Api-App-Key": "PlgvMymc7f3tQnJ6",
}


async def chat_test(title: str, model: str, speaker: str, tts_format: str = "pcm_s16le",
                    wait_seconds: float = 25.0):
    hdrs = dict(BASE_HEADERS)
    hdrs["X-Api-Connect-Id"] = generate_connect_id()
    ws = await websockets.connect(URL, additional_headers=hdrs, max_size=None)
    sid = generate_session_id()
    try:
        await ws.send(build_event_frame(ClientEvent.START_CONNECTION, {}))
        await ws.recv()
        payload = {
            "tts": {
                "speaker": speaker,
                "audio_config": {"channel": 1, "format": tts_format, "sample_rate": 24000},
            },
            "dialog": {"extra": {"model": model}},
        }
        await ws.send(build_event_frame(ClientEvent.START_SESSION, payload, session_id=sid))
        # Wait SessionStarted
        while True:
            p = parse_server_frame(await asyncio.wait_for(ws.recv(), timeout=8))
            if p.event_id == ServerEvent.SESSION_STARTED:
                break
            if p.msg_type == MsgType.ERROR:
                print(f"\n[{title}] start error: {p.payload_dict}")
                return

        await ws.send(
            build_event_frame(
                ClientEvent.CHAT_TEXT_QUERY,
                {"content": "你好，介绍一下自己，一句话就好。"},
                session_id=sid,
            )
        )

        txt = ""
        audio_bytes = 0
        tts_types = []
        end = asyncio.get_running_loop().time() + wait_seconds
        ended = False
        while asyncio.get_running_loop().time() < end and not ended:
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
                txt += d.get("content", "")
            elif p.event_id == ServerEvent.TTS_SENTENCE_START:
                tts_types.append(d.get("tts_type", "?"))
            elif p.event_id == ServerEvent.TTS_RESPONSE and p.payload:
                audio_bytes += len(p.payload)
            elif p.event_id == ServerEvent.TTS_ENDED:
                ended = True
            elif p.event_id == ServerEvent.CHAT_ENDED:
                # keep draining a bit in case tts trails after
                pass
            elif p.msg_type == MsgType.ERROR:
                print(f"[{title}] ERROR code={p.error_code} msg={d.get('error')}")
                return
            elif p.event_id == ServerEvent.DIALOG_COMMON_ERROR:
                print(f"[{title}] DialogError: {d}")
                return
        print(
            f"[{title}] model={model} speaker={speaker} format={tts_format}\n"
            f"   text({len(txt)}): {txt[:60]}\n"
            f"   tts_audio_bytes={audio_bytes}  tts_types={tts_types}"
        )
    finally:
        try:
            await ws.send(build_event_frame(ClientEvent.FINISH_SESSION, {}, session_id=sid))
            await ws.send(build_event_frame(ClientEvent.FINISH_CONNECTION, {}))
        except Exception:
            pass
        await ws.close()


async def main():
    # Try each with pcm_s16le (current code) and plain "pcm" (doc's exact string)
    cases = [
        ("SC     pcm_s16le", "SC",       "ICL_zh_female_keainvsheng_tob",  "pcm_s16le"),
        ("SC     pcm",       "SC",       "ICL_zh_female_keainvsheng_tob",  "pcm"),
        ("1.2.1.0 pcm_s16le","1.2.1.0",  "zh_female_vv_jupiter_bigtts",    "pcm_s16le"),
        ("1.2.1.0 pcm",      "1.2.1.0",  "zh_female_vv_jupiter_bigtts",    "pcm"),
        ("1.2.1.1 pcm_s16le","1.2.1.1",  "zh_female_vv_jupiter_bigtts",    "pcm_s16le"),
        ("2.2.0.0 pcm_s16le","2.2.0.0",  "saturn_zh_female_keainvsheng_tob","pcm_s16le"),
        ("O      pcm_s16le", "O",        "zh_female_vv_jupiter_bigtts",    "pcm_s16le"),
    ]
    for case in cases:
        await chat_test(*case)
        await asyncio.sleep(0.5)


if __name__ == "__main__":
    asyncio.run(main())
