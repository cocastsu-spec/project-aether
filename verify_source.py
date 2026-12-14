#!/usr/bin/env python3
"""Verify parseable source and the two shipped Visual20 source pins."""
import ast
import hashlib
from pathlib import Path

root = Path(__file__).resolve().parent
n = 0
for path in sorted(root.rglob("*.py")):
    if not any(part.startswith(".") for part in path.relative_to(root).parts):
        ast.parse(path.read_bytes(), filename=str(path.relative_to(root)))
        n += 1

n_pinned = 0
for variant in ("baseline", "candidate"):
    directory = root / "visual20" / "opt" / variant
    for line in (directory / "SOURCE.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        file = (directory / name.removeprefix("*")).resolve(strict=True)
        if not file.is_relative_to(directory) or hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Source mismatch: {variant}/{name}")
        n_pinned += 1
print(f"Parsed {n} Python files; verified {n_pinned} pinned Visual20 sources.")
