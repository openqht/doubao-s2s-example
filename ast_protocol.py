"""
Doubao AST 2.0 (同声传译) - Protobuf WebSocket helpers.

Endpoint: wss://openspeech.bytedance.com/api/v4/ast/v2/translate

The protocol is a single `TranslateRequest` / `TranslateResponse` protobuf
message per WebSocket binary frame (no length prefix or envelope).

Generated pb2 modules live under ./ast_pb2/, produced by:
  protoc --proto_path=ast_protos --python_out=ast_pb2  (see ast_protos/*.proto)
"""

from __future__ import annotations

import os
import sys
import uuid
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

_PB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ast_pb2")
if _PB_DIR not in sys.path:
    sys.path.insert(0, _PB_DIR)

from common import events_pb2 as _events_pb  # noqa: E402
from products.understanding.ast import ast_service_pb2 as _ast_pb  # noqa: E402

TranslateRequest = _ast_pb.TranslateRequest
TranslateResponse = _ast_pb.TranslateResponse
EventType = _events_pb.Type


AST_WS_URL = "wss://openspeech.bytedance.com/api/v4/ast/v2/translate"
AST_RESOURCE_ID = "volc.service_type.10053"

INPUT_SAMPLE_RATE = 16000
OUTPUT_SAMPLE_RATE = 24000

SUCCESS_STATUS_CODES = {0, 20000000}


class AstEvent(IntEnum):
    """Alias enum for readability; values match data.speech.event.Type."""
    START_SESSION = 100
    FINISH_SESSION = 102
    TASK_REQUEST = 200
    UPDATE_CONFIG = 201

    SESSION_STARTED = 150
    SESSION_FINISHED = 152
    SESSION_FAILED = 153
    USAGE_RESPONSE = 154

    TTS_SENTENCE_START = 350
    TTS_SENTENCE_END = 351
    TTS_RESPONSE = 352
    TTS_ENDED = 359

    AUDIO_MUTED = 250

    SOURCE_SUBTITLE_START = 650
    SOURCE_SUBTITLE_RESPONSE = 651
    SOURCE_SUBTITLE_END = 652

    TRANSLATION_SUBTITLE_START = 653
    TRANSLATION_SUBTITLE_RESPONSE = 654
    TRANSLATION_SUBTITLE_END = 655


def event_name(event_id: int) -> str:
    """Convert numeric event id to its proto enum name (e.g. 150 -> SessionStarted)."""
    try:
        return _events_pb.Type.Name(event_id)
    except ValueError:
        return f"Unknown({event_id})"


@dataclass
class ParsedAstFrame:
    event_id: int
    event_name: str
    text: str = ""
    audio: bytes = b""
    session_id: str = ""
    status_code: int = 0
    message: str = ""
    start_time_ms: int = 0
    end_time_ms: int = 0
    sequence: int = 0


def build_start_session(
    *,
    app_key: str,
    session_id: str,
    connection_id: str,
    sequence: int,
    mode: str,
    source_language: str,
    target_language: str,
    speaker_id: str = "",
    target_format: str = "pcm",
    target_rate: int = OUTPUT_SAMPLE_RATE,
) -> bytes:
    """Build a StartSession TranslateRequest frame.

    mode: "s2s" or "s2t"
    target_format: "pcm" | "ogg_opus" (only meaningful when mode == s2s)
    """
    req = TranslateRequest()
    req.event = EventType.StartSession

    req.request_meta.Endpoint = AST_RESOURCE_ID
    req.request_meta.AppKey = app_key
    req.request_meta.ResourceID = AST_RESOURCE_ID
    req.request_meta.ConnectionID = connection_id
    req.request_meta.SessionID = session_id
    req.request_meta.Sequence = sequence

    req.user.uid = "doubao-s2s-web"
    req.user.platform = "web"

    req.source_audio.format = "pcm"
    req.source_audio.codec = "raw"
    req.source_audio.rate = INPUT_SAMPLE_RATE
    req.source_audio.bits = 16
    req.source_audio.channel = 1

    if mode == "s2s":
        req.target_audio.format = target_format
        req.target_audio.rate = target_rate

    req.request.mode = mode
    req.request.source_language = source_language
    req.request.target_language = target_language
    if speaker_id:
        req.request.speaker_id = speaker_id

    return req.SerializeToString()


def build_task_request(
    audio_bytes: bytes,
    *,
    session_id: str,
    connection_id: str,
    sequence: int,
) -> bytes:
    """Build a TaskRequest frame carrying a chunk of source PCM audio."""
    req = TranslateRequest()
    req.event = EventType.TaskRequest
    req.request_meta.SessionID = session_id
    req.request_meta.ConnectionID = connection_id
    req.request_meta.Sequence = sequence
    req.source_audio.binary_data = audio_bytes
    return req.SerializeToString()


def build_finish_session(*, session_id: str, connection_id: str, sequence: int) -> bytes:
    req = TranslateRequest()
    req.event = EventType.FinishSession
    req.request_meta.SessionID = session_id
    req.request_meta.ConnectionID = connection_id
    req.request_meta.Sequence = sequence
    return req.SerializeToString()


def parse_server_frame(data: bytes) -> ParsedAstFrame:
    resp = TranslateResponse()
    resp.ParseFromString(data)

    meta = resp.response_meta if resp.HasField("response_meta") else None

    return ParsedAstFrame(
        event_id=int(resp.event),
        event_name=event_name(int(resp.event)),
        text=resp.text or "",
        audio=bytes(resp.data) if resp.data else b"",
        session_id=meta.SessionID if meta else "",
        status_code=meta.StatusCode if meta else 0,
        message=meta.Message if meta else "",
        start_time_ms=int(resp.start_time),
        end_time_ms=int(resp.end_time),
        sequence=meta.Sequence if meta else 0,
    )


def is_error_status(status_code: int) -> bool:
    return status_code not in SUCCESS_STATUS_CODES


def generate_id() -> str:
    return str(uuid.uuid4())
