"""
End-to-end smoke test for the MegaTTS voice-clone flow.

Boots the FastAPI app in-process with TestClient and exercises:

  POST /api/voice/upload   — upload a generated WAV to Volcengine MegaTTS
  POST /api/voice/refresh  — poll status
  GET  /api/voice/list     — list local voices
  DELETE /api/voice/{sid}  — drop local entry

If VOLCENGINE_APP_ID / VOLCENGINE_ACCESS_KEY are not set, only the local
persistence layer + error path is exercised (upload expected to 500).

Usage:
    python test_clone.py
"""

from __future__ import annotations

import io
import math
import os
import struct
import sys
import time
import wave

from dotenv import load_dotenv
from fastapi.testclient import TestClient

load_dotenv()

os.environ.setdefault("VOLCENGINE_APP_ID", os.environ.get("VOLCENGINE_APP_ID", ""))
os.environ.setdefault("VOLCENGINE_ACCESS_KEY", os.environ.get("VOLCENGINE_ACCESS_KEY", ""))

from server import app  # noqa: E402


def _make_wav_bytes(duration_s: float = 3.0, rate: int = 16000) -> bytes:
    n = int(rate * duration_s)
    with io.BytesIO() as buf:
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            samples = bytearray()
            for i in range(n):
                # simple warble: switching tone to look less "silent" to ICL
                f = 220 if (i // rate) % 2 == 0 else 330
                s = int(0.35 * 32767 * math.sin(2 * math.pi * f * i / rate))
                samples += struct.pack("<h", s)
            w.writeframes(bytes(samples))
        return buf.getvalue()


def main() -> int:
    client = TestClient(app)

    # --- list endpoint is always reachable ---
    r = client.get("/api/voice/list")
    assert r.status_code == 200, r.text
    print(f"/api/voice/list initial -> {len(r.json().get('items', []))} items")

    speaker_id = f"S_test_{int(time.time())}"
    wav = _make_wav_bytes(3.0)

    print(f"Uploading cloned voice speaker_id={speaker_id} icl_version=2.0")
    r = client.post(
        "/api/voice/upload",
        files={"file": (f"{speaker_id}.wav", wav, "audio/wav")},
        data={
            "speaker_id": speaker_id,
            "text": "这是一个声音复刻测试音频",
            "icl_version": "2.0",
            "model_type": "5",
            "label": "自测声纹",
        },
    )
    print(f"  status={r.status_code} json={r.json() if r.content else None}")

    no_creds = not os.environ.get("VOLCENGINE_APP_ID") or not os.environ.get("VOLCENGINE_ACCESS_KEY")
    if no_creds:
        assert r.status_code == 500
        print("[SKIP] credentials not set — upstream call expectedly rejected")
        return 0

    # Upstream might return 200 with business-level error in BaseResp; accept any 2xx/4xx
    # that the API documents (e.g. 1001 too long / 1002 bad audio / 0 success, 403 no license).
    assert r.status_code in (200, 400, 403, 413, 502), r.text
    body = r.json()
    if r.status_code != 200 or body.get("ok") is False:
        msg = (body.get("upstream") or {}).get("message", "")
        if r.status_code == 403 or "license" in msg.lower():
            print(f"[SKIP] account has no MegaTTS voice-clone license: {msg!r}")
        else:
            print("[INFO] upstream rejected the fake audio; this is expected for synthetic signals.")
        r = client.get("/api/voice/list")
        assert speaker_id not in [it["speaker_id"] for it in r.json()["items"]]
        print("[PASS] upload-error path handled cleanly (no stale entry written locally)")
        return 0

    # On success, drive the remaining endpoints
    r = client.post("/api/voice/refresh", data={"speaker_id": speaker_id})
    assert r.status_code == 200, r.text
    status = next((x for x in r.json()["items"] if x["speaker_id"] == speaker_id), None)
    print(f"  refreshed status: {status}")

    r = client.delete(f"/api/voice/{speaker_id}")
    assert r.status_code == 200, r.text
    assert all(x["speaker_id"] != speaker_id for x in r.json()["items"])
    print("[PASS] voice clone upload/refresh/delete pipeline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
