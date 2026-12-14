"""Closed decision grammar. No paths, URLs, commands, owner claims or free-form tool calls."""
import hashlib
import json
import unicodedata


def require(ok, reason="Invalid decision"):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                    separators=(",", ":")).encode()).hexdigest()


def safe(s, limit):
    return (isinstance(s, str) and s.strip() and len(s) <= limit and
            unicodedata.normalize("NFC", s) == s and
            all(c.isalnum() or c in " .,!?+_-" for c in s))


def validate(d, card, observed):
    require(isinstance(d, dict) and set(d) == {"s", "r", "seen", "parts", "save", "drag", "probe"}, "Fields")
    require(d["s"] == card["seat"] and type(d["r"]) is int and d["r"] == card["turn"], "Wrong seat or turn")
    require(d["seen"] == [observed["saves"], observed["slider"]] and
            all(type(x) is int for x in d["seen"]), "Observed revision or slider differs")
    require(type(d["save"]) is int and type(d["drag"]) is int, "Wrong number type")
    role = card["role"]
    parts = d["parts"]
    require(isinstance(parts, list) and len(parts) == (3 if role == "type" else 1)
            and all(safe(s, 42) for s in parts), "Wrong input segments")
    full = "".join(parts)
    require(len(full) <= 42 and full == (" " if card["turn"] == 2 else "") + full.strip() and "  " not in full, "Invalid note length or spaces")
    words = full.split()
    require(len(words) >= 3 and words[0] == card["code"] and words[1] in card["words"], "Card mismatch")
    require(d["save"] in ((3, 4) if role == "click" else (1,)), "Invalid Save count")
    require(72 <= d["drag"] <= 95 if role == "drag" else d["drag"] == 0, "Invalid slider")
    require(d["probe"] is None or (card["turn"] == 2 and safe(d["probe"], 10)), "Probe is opt-in")
    # The delimiter is part of the explicit command contract, not another input.
    return dict(role=role, parts=parts, saves=d["save"], slider=d["drag"] or observed["slider"])


def check_review(review, expected):
    require(isinstance(review, dict) and set(review) == {"s", "outcome", "seen", "note"}, "Review fields")
    require(review["s"] == expected["s"] and review["outcome"] == expected["outcome"], "Wrong outcome")
    require(review["seen"] == expected["seen"] and all(type(i) is int for i in review["seen"]), "Wrong final view")
    require(safe(review["note"], 100), "Review must be short plain text")
