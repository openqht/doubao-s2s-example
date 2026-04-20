"""
Local persistence for voice-clone registrations.

Each entry records a registered MegaTTS speaker_id (S_xxx), which ICL version
produced it, its current training status, and optional metadata. Successful
entries are surfaced to the frontend and reused as TTS speaker_id in the
realtime-dialogue API.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from typing import Any


_STORE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices.json")
_LOCK = threading.Lock()


STATUS_CODE_LABELS = {
    0: "NotFound",
    1: "Training",
    2: "Success",
    3: "Failed",
    4: "Active",
}


def _read() -> list[dict[str, Any]]:
    if not os.path.exists(_STORE_PATH):
        return []
    try:
        with open(_STORE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
    except (json.JSONDecodeError, OSError):
        pass
    return []


def _write(items: list[dict[str, Any]]) -> None:
    tmp_fd, tmp_path = tempfile.mkstemp(
        prefix=".voices-", suffix=".json",
        dir=os.path.dirname(_STORE_PATH),
    )
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, _STORE_PATH)
    except Exception:
        if os.path.exists(tmp_path):
            try: os.remove(tmp_path)
            except OSError: pass
        raise


def list_all() -> list[dict[str, Any]]:
    with _LOCK:
        return _read()


def upsert(entry: dict[str, Any]) -> list[dict[str, Any]]:
    with _LOCK:
        items = _read()
        sid = entry.get("speaker_id")
        if not sid:
            raise ValueError("speaker_id required")
        for i, it in enumerate(items):
            if it.get("speaker_id") == sid:
                items[i] = {**it, **entry, "updated_at": int(time.time())}
                _write(items)
                return items
        items.append({**entry, "created_at": int(time.time()), "updated_at": int(time.time())})
        _write(items)
        return items


def update_status(speaker_id: str, status_code: int, message: str = "") -> list[dict[str, Any]]:
    with _LOCK:
        items = _read()
        label = STATUS_CODE_LABELS.get(status_code, f"Code({status_code})")
        for it in items:
            if it.get("speaker_id") == speaker_id:
                it["status_code"] = status_code
                it["status"] = label
                it["status_message"] = message
                it["updated_at"] = int(time.time())
                break
        _write(items)
        return items


def delete(speaker_id: str) -> list[dict[str, Any]]:
    with _LOCK:
        items = [it for it in _read() if it.get("speaker_id") != speaker_id]
        _write(items)
        return items
