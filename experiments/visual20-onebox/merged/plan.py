"""Reproducible challenge rule. Each client chooses from its own observed state."""
import hashlib
import json
import re


def choose(nonce, ref, n, seat, text, slider):
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise ValueError("Invalid synthetic challenge")
    payload = json.dumps([nonce, ref, n, seat, text, slider], sort_keys=True).encode()
    digest = hashlib.sha256(payload).hexdigest()
    role = ("click", "type", "drag")[("ABC".index(seat) - n + 1) % 3] if n else "append"
    words = ["Gió", "Nắng", "Mây", "Đồi"]
    token = words[int(digest[0], 16) % len(words)]
    segments = [f"/{seat}:{token}-", digest[:7], ":" + digest[7:15]]
    if role == "drag":
        target = (82 if slider < 50 else 4) + (int(digest[15:17], 16) % 14)
    else:
        target = slider
    return {"role": role, "nonce": nonce, "digest": digest, "parts": segments,
            "slider": target, "saves": 3 + int(digest[18], 16) % 2 if role == "click" else 1}
