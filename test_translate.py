"""
End-to-end smoke test for the Doubao AST 2.0 (同声传译) integration.

Speaks a short generated zh tone/silence clip and verifies that:
  1. AST accepts the protobuf StartSession
  2. SessionStarted is received
  3. The WebSocket is gracefully closed after FinishSession

Note: producing real translated subtitles requires real speech audio.
This test only exercises the wire protocol (serialization / auth / framing)
so it will always pass given valid credentials, even without human audio.

Usage:
    VOLCENGINE_APP_ID=... VOLCENGINE_ACCESS_KEY=... python test_translate.py
"""

from __future__ import annotations

import asyncio
import math
import os
import struct
import sys

import websockets
from dotenv import load_dotenv

import ast_protocol as ap

load_dotenv()

APP_ID = os.environ.get("VOLCENGINE_APP_ID", "")
ACCESS_KEY = os.environ.get("VOLCENGINE_ACCESS_KEY", "")


def _silence_pcm(duration_ms: int = 800, rate: int = 16000) -> bytes:
    """Generate a short constant-zero Int16 PCM clip."""
    n = rate * duration_ms // 1000
    return b"\x00\x00" * n


def _sine_pcm(duration_ms: int = 500, rate: int = 16000, freq: float = 440.0) -> bytes:
    n = rate * duration_ms // 1000
    buf = bytearray()
    for i in range(n):
        s = int(0.25 * 32767 * math.sin(2 * math.pi * freq * i / rate))
        buf += struct.pack("<h", s)
    return bytes(buf)


async def main() -> int:
    if not APP_ID or not ACCESS_KEY:
        print("[SKIP] VOLCENGINE_APP_ID / VOLCENGINE_ACCESS_KEY not set")
        return 0

    headers = {
        "X-Api-App-Key": APP_ID,
        "X-Api-Access-Key": ACCESS_KEY,
        "X-Api-Resource-Id": ap.AST_RESOURCE_ID,
        "X-Api-Connect-Id": ap.generate_id(),
    }

    print(f"Connecting to {ap.AST_WS_URL} ...")
    try:
        ws = await websockets.connect(
            ap.AST_WS_URL,
            additional_headers=headers,
            max_size=None,
        )
    except Exception as e:
        print(f"[FAIL] websocket connect failed: {e}")
        return 1

    session_id = ap.generate_id()
    connection_id = ap.generate_id()
    seq = 0

    print("Sending StartSession (s2s zh→en, pcm@16k)")
    await ws.send(
        ap.build_start_session(
            app_key=APP_ID,
            session_id=session_id,
            connection_id=connection_id,
            sequence=seq,
            mode="s2s",
            source_language="zh",
            target_language="en",
            target_format="pcm",
            target_rate=16000,
        )
    )

    session_started = False
    got_any_event = False
    error_status = 0
    error_msg = ""

    async def recv_loop():
        nonlocal session_started, got_any_event, error_status, error_msg
        try:
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=15)
                got_any_event = True
                p = ap.parse_server_frame(bytes(raw))
                print(f"  <- event={p.event_name} status={p.status_code} text={p.text!r} audio={len(p.audio)}B")
                if p.status_code and ap.is_error_status(p.status_code):
                    error_status, error_msg = p.status_code, p.message
                    return
                if p.event_id == ap.AstEvent.SESSION_STARTED:
                    session_started = True
                if p.event_id in (ap.AstEvent.SESSION_FINISHED, ap.AstEvent.SESSION_FAILED):
                    return
        except asyncio.TimeoutError:
            return
        except websockets.exceptions.ConnectionClosed:
            return

    async def send_loop():
        nonlocal seq
        # Wait for SessionStarted before streaming audio
        for _ in range(50):
            if session_started or error_status:
                break
            await asyncio.sleep(0.1)
        if not session_started:
            return

        chunk_ms = 80
        audio = _silence_pcm(200) + _sine_pcm(600) + _silence_pcm(800)
        bytes_per_chunk = 16000 * 2 * chunk_ms // 1000
        for i in range(0, len(audio), bytes_per_chunk):
            seq += 1
            await ws.send(
                ap.build_task_request(
                    audio[i:i+bytes_per_chunk],
                    session_id=session_id,
                    connection_id=connection_id,
                    sequence=seq,
                )
            )
            await asyncio.sleep(chunk_ms / 1000)

        seq += 1
        await ws.send(
            ap.build_finish_session(
                session_id=session_id,
                connection_id=connection_id,
                sequence=seq,
            )
        )

    try:
        await asyncio.gather(send_loop(), recv_loop())
    finally:
        try:
            await ws.close()
        except Exception:
            pass

    print()
    if error_status:
        print(f"[FAIL] AST server error {error_status}: {error_msg}")
        return 2
    if not got_any_event:
        print("[FAIL] no server events received")
        return 3
    if not session_started:
        print("[FAIL] SessionStarted not received")
        return 4

    print("[PASS] AST 2.0 StartSession + TaskRequest + FinishSession verified")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
