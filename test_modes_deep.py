"""Deep verification of model parameters.

Uses features that are documented as version-specific to distinguish whether the
server *actually* honoured the model value or just accepted the StartSession
payload blindly.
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

load_dotenv()

URL = "wss://openspeech.bytedance.com/api/v3/realtime/dialogue"
BASE_HEADERS = {
    "X-Api-App-ID": os.getenv("VOLCENGINE_APP_ID", ""),
    "X-Api-Access-Key": os.getenv("VOLCENGINE_ACCESS_KEY", ""),
    "X-Api-Resource-Id": "volc.speech.dialog",
    "X-Api-App-Key": "PlgvMymc7f3tQnJ6",
}


async def run_case(title: str, start_payload: dict, wait_seconds: float = 8.0) -> None:
    hdrs = dict(BASE_HEADERS)
    hdrs["X-Api-Connect-Id"] = generate_connect_id()

    ws = await websockets.connect(URL, additional_headers=hdrs, max_size=None)
    sid = generate_session_id()
    try:
        await ws.send(build_event_frame(ClientEvent.START_CONNECTION, {}))
        await ws.recv()  # ConnectionStarted
        await ws.send(build_event_frame(ClientEvent.START_SESSION, start_payload, session_id=sid))

        events = []
        end = asyncio.get_running_loop().time() + wait_seconds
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
            if p.msg_type == MsgType.ERROR:
                events.append(f"ERROR code={p.error_code} msg={d.get('error')}")
                break
            eid = p.event_id
            if eid == ServerEvent.SESSION_STARTED:
                events.append(f"SessionStarted dlg={d.get('dialog_id','')[:8]}")
            elif eid == ServerEvent.SESSION_FAILED:
                events.append(f"SessionFailed err={d.get('error')}")
                break
            elif eid == ServerEvent.DIALOG_COMMON_ERROR:
                events.append(f"DialogCommonError {d}")
                break
            elif eid == ServerEvent.TTS_SENTENCE_START:
                events.append(f"TTSStart tts_type={d.get('tts_type')} text={d.get('text','')[:40]}")
            elif eid == ServerEvent.CHAT_RESPONSE:
                events.append(f"ChatResp text={d.get('content','')[:30]}")
            elif eid == ServerEvent.CHAT_ENDED:
                events.append("ChatEnded")
                break
    finally:
        try:
            await ws.send(build_event_frame(ClientEvent.FINISH_SESSION, {}, session_id=sid))
            await ws.send(build_event_frame(ClientEvent.FINISH_CONNECTION, {}))
        except Exception:
            pass
        await ws.close()

    print(f"\n=== {title} ===")
    for e in events:
        print("  •", e)


def build_payload(model: str, speaker: str, **extra_dialog_extra) -> dict:
    return {
        "tts": {
            "speaker": speaker,
            "audio_config": {"channel": 1, "format": "pcm_s16le", "sample_rate": 24000},
        },
        "dialog": {"extra": {"model": model, **extra_dialog_extra}},
    }


async def main():
    # ------------------------------------------------------------------
    # Test 1: enable_music=true on different model values
    # Doc says: enable_music ONLY supports model=1.2.1.1
    # ------------------------------------------------------------------
    for m in ["1.2.1.0", "1.2.1.1", "O", "2.2.0.0"]:
        await run_case(
            f"enable_music=true with model={m}",
            build_payload(m, "zh_female_vv_jupiter_bigtts", enable_music=True),
            wait_seconds=5,
        )

    # ------------------------------------------------------------------
    # Test 2: mismatched speaker (ICL_ cloned voice with O-series model)
    # Doc says: ICL_ speakers only work on SC version.
    # ------------------------------------------------------------------
    await run_case(
        "Mismatch: O model + ICL_ speaker",
        build_payload("O", "ICL_zh_female_keainvsheng_tob"),
        wait_seconds=5,
    )
    await run_case(
        "Mismatch: 2.2.0.0 + jupiter speaker",
        build_payload("2.2.0.0", "zh_female_vv_jupiter_bigtts"),
        wait_seconds=5,
    )
    await run_case(
        "Mismatch: 1.2.1.1 + saturn_ speaker",
        build_payload("1.2.1.1", "saturn_zh_female_keainvsheng_tob"),
        wait_seconds=5,
    )

    # ------------------------------------------------------------------
    # Test 3: does the server treat unknown model "SC"/"O" as valid?
    # We'll ask a text query and see if TTS actually streams back.
    # ------------------------------------------------------------------
    for m, sp in [
        ("SC", "ICL_zh_female_keainvsheng_tob"),
        ("O", "zh_female_vv_jupiter_bigtts"),
        ("1.2.1.0", "zh_female_vv_jupiter_bigtts"),
    ]:
        await run_case_chat(f"TextQuery on model={m}", m, sp)


async def run_case_chat(title: str, model: str, speaker: str) -> None:
    hdrs = dict(BASE_HEADERS)
    hdrs["X-Api-Connect-Id"] = generate_connect_id()

    ws = await websockets.connect(URL, additional_headers=hdrs, max_size=None)
    sid = generate_session_id()
    try:
        await ws.send(build_event_frame(ClientEvent.START_CONNECTION, {}))
        await ws.recv()
        await ws.send(
            build_event_frame(
                ClientEvent.START_SESSION, build_payload(model, speaker), session_id=sid
            )
        )

        started = False
        for _ in range(10):
            msg = await asyncio.wait_for(ws.recv(), timeout=5)
            p = parse_server_frame(msg)
            if p.event_id == ServerEvent.SESSION_STARTED:
                started = True
                break
            if p.msg_type == MsgType.ERROR or p.event_id == ServerEvent.SESSION_FAILED:
                print(f"\n=== {title} ===\n  • could not start: {p.payload_dict}")
                return

        if not started:
            print(f"\n=== {title} ===\n  • no SessionStarted")
            return

        await ws.send(
            build_event_frame(
                ClientEvent.CHAT_TEXT_QUERY,
                {"content": "你好呀，请用一句话介绍自己。"},
                session_id=sid,
            )
        )

        chat_text = ""
        tts_audio_bytes = 0
        end = asyncio.get_running_loop().time() + 15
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
                chat_text += d.get("content", "")
            elif p.event_id == ServerEvent.TTS_RESPONSE and p.payload:
                tts_audio_bytes += len(p.payload)
            elif p.event_id == ServerEvent.CHAT_ENDED:
                break
            elif p.msg_type == MsgType.ERROR:
                print(f"\n=== {title} ===\n  • ERROR code={p.error_code} msg={d.get('error')}")
                return
        print(
            f"\n=== {title} ===\n  • reply_chars={len(chat_text)}  tts_bytes={tts_audio_bytes}\n"
            f"  • text: {chat_text[:80]}"
        )
    finally:
        try:
            await ws.send(build_event_frame(ClientEvent.FINISH_SESSION, {}, session_id=sid))
            await ws.send(build_event_frame(ClientEvent.FINISH_CONNECTION, {}))
        except Exception:
            pass
        await ws.close()


if __name__ == "__main__":
    asyncio.run(main())
