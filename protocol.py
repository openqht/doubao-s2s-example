"""
Volcengine Doubao Realtime Voice API - Binary Protocol Encoder/Decoder

Protocol structure:
  [Header 4B] [Optional fields] [Payload size 4B] [Payload]

Header (4 bytes):
  Byte 0: version(4b) | header_size(4b)   -> always 0x11
  Byte 1: msg_type(4b) | flags(4b)
  Byte 2: serialization(4b) | compression(4b)
  Byte 3: reserved                         -> always 0x00

Optional fields (based on flags):
  error_code(4B)       when msg_type == ERROR
  sequence(4B)         when flags & 0b0011 in (1, 3)
  event_id(4B)         when flags & 0b0100
  connect_id_size(4B) + connect_id   for connect-level events
  session_id_size(4B) + session_id   for session-level events (>=100)
"""

import gzip
import json
import struct
import uuid
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Optional


PROTOCOL_VERSION = 0x1
HEADER_SIZE_UNITS = 0x1  # 1 unit = 4 bytes
FLAG_EVENT = 0b0100


class MsgType(IntEnum):
    FULL_CLIENT_REQUEST = 0b0001
    FULL_SERVER_RESPONSE = 0b1001
    AUDIO_ONLY_REQUEST = 0b0010
    AUDIO_ONLY_RESPONSE = 0b1011
    ERROR = 0b1111


class Serialization(IntEnum):
    RAW = 0b0000
    JSON = 0b0001


class ClientEvent(IntEnum):
    START_CONNECTION = 1
    FINISH_CONNECTION = 2
    START_SESSION = 100
    FINISH_SESSION = 102
    TASK_REQUEST = 200
    SAY_HELLO = 300
    END_ASR = 400
    CHAT_TTS_TEXT = 500
    CHAT_TEXT_QUERY = 501
    CHAT_RAG_TEXT = 502
    CONVERSATION_CREATE = 510
    CONVERSATION_UPDATE = 511
    CONVERSATION_RETRIEVE = 512
    CONVERSATION_DELETE = 514


class ServerEvent(IntEnum):
    CONNECTION_STARTED = 50
    CONNECTION_FAILED = 51
    CONNECTION_FINISHED = 52
    SESSION_STARTED = 150
    SESSION_FINISHED = 152
    SESSION_FAILED = 153
    USAGE_RESPONSE = 154
    TTS_SENTENCE_START = 350
    TTS_SENTENCE_END = 351
    TTS_RESPONSE = 352
    TTS_ENDED = 359
    ASR_INFO = 450
    ASR_RESPONSE = 451
    ASR_ENDED = 459
    CHAT_RESPONSE = 550
    CHAT_TEXT_QUERY_CONFIRMED = 553
    CHAT_ENDED = 559
    CONVERSATION_CREATED = 567
    CONVERSATION_UPDATED = 568
    CONVERSATION_RETRIEVED = 569
    CONVERSATION_DELETED = 571
    DIALOG_COMMON_ERROR = 599


CONNECT_LEVEL_EVENTS = frozenset({1, 2, 50, 51, 52})


@dataclass
class ParsedFrame:
    msg_type: int = 0
    flags: int = 0
    serialization: int = 0
    compression: int = 0
    event_id: Optional[int] = None
    session_id: Optional[str] = None
    connect_id: Optional[str] = None
    sequence: Optional[int] = None
    error_code: Optional[int] = None
    payload: Optional[bytes] = None
    payload_dict: Optional[dict] = None


def _build_header(msg_type: int, flags: int, serialization: int, compression: int = 0) -> bytes:
    return bytes([
        (PROTOCOL_VERSION << 4) | HEADER_SIZE_UNITS,
        (msg_type << 4) | (flags & 0x0F),
        (serialization << 4) | (compression & 0x0F),
        0x00,
    ])


def build_event_frame(
    event_id: int,
    payload_dict: Optional[dict] = None,
    session_id: Optional[str] = None,
    connect_id: Optional[str] = None,
) -> bytes:
    """Build a Full-client-request frame carrying a JSON event."""
    header = _build_header(MsgType.FULL_CLIENT_REQUEST, FLAG_EVENT, Serialization.JSON)
    buf = bytearray(header)

    buf.extend(struct.pack(">I", event_id))

    if connect_id and event_id in CONNECT_LEVEL_EVENTS:
        cid = connect_id.encode("utf-8")
        buf.extend(struct.pack(">I", len(cid)))
        buf.extend(cid)

    if session_id and event_id not in CONNECT_LEVEL_EVENTS:
        sid = session_id.encode("utf-8")
        buf.extend(struct.pack(">I", len(sid)))
        buf.extend(sid)

    payload_bytes = json.dumps(payload_dict or {}, ensure_ascii=False).encode("utf-8")
    buf.extend(struct.pack(">I", len(payload_bytes)))
    buf.extend(payload_bytes)

    return bytes(buf)


def build_audio_frame(audio_data: bytes, session_id: str) -> bytes:
    """Build an Audio-only-request frame for uploading PCM audio (TaskRequest)."""
    header = _build_header(MsgType.AUDIO_ONLY_REQUEST, FLAG_EVENT, Serialization.RAW)
    buf = bytearray(header)

    buf.extend(struct.pack(">I", ClientEvent.TASK_REQUEST))

    sid = session_id.encode("utf-8")
    buf.extend(struct.pack(">I", len(sid)))
    buf.extend(sid)

    buf.extend(struct.pack(">I", len(audio_data)))
    buf.extend(audio_data)

    return bytes(buf)


def parse_server_frame(data: bytes) -> ParsedFrame:
    """Parse a binary frame received from the Volcengine server."""
    if len(data) < 4:
        raise ValueError(f"Frame too short: {len(data)} bytes")

    frame = ParsedFrame(
        msg_type=(data[1] >> 4) & 0x0F,
        flags=data[1] & 0x0F,
        serialization=(data[2] >> 4) & 0x0F,
        compression=data[2] & 0x0F,
    )

    pos = 4

    if frame.msg_type == MsgType.ERROR and pos + 4 <= len(data):
        frame.error_code = struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4

    seq_mode = frame.flags & 0b0011
    if seq_mode in (0b0001, 0b0011) and pos + 4 <= len(data):
        frame.sequence = struct.unpack(">i", data[pos : pos + 4])[0]
        pos += 4

    if frame.flags & FLAG_EVENT and pos + 4 <= len(data):
        frame.event_id = struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4

        is_session_level = frame.event_id >= 100
        if is_session_level and pos + 4 <= len(data):
            sid_len = struct.unpack(">I", data[pos : pos + 4])[0]
            pos += 4
            if sid_len > 0 and pos + sid_len <= len(data):
                frame.session_id = data[pos : pos + sid_len].decode("utf-8", errors="replace")
                pos += sid_len

    if pos + 4 <= len(data):
        payload_size = struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4
        if payload_size > 0 and pos + payload_size <= len(data):
            raw_payload = data[pos : pos + payload_size]

            if frame.compression == 1:
                raw_payload = gzip.decompress(raw_payload)

            frame.payload = raw_payload

            if frame.serialization == Serialization.JSON:
                try:
                    frame.payload_dict = json.loads(raw_payload.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    pass

    return frame


def generate_session_id() -> str:
    return str(uuid.uuid4())


def generate_connect_id() -> str:
    return str(uuid.uuid4())
