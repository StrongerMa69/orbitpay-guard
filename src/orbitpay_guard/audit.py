"""Persistent, tamper-evident audit log for OrbitPay Guard decisions.

Every decision (approved or denied) is appended as one JSON line with a
SHA-256 hash chain: each entry commits to the previous entry's hash, so
deleting or editing history breaks verification. No secrets are logged —
only destination, asset, amount, memo, reasons and the request hash.
"""
from __future__ import annotations
import hashlib, json, os, time

GENESIS = "0" * 64


def _entry_hash(prev_hash: str, payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(prev_hash.encode() + body).hexdigest()


class AuditLog:
    def __init__(self, path: str):
        self.path = path
        self._prev = GENESIS
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        try:
                            self._prev = json.loads(line)["entry_hash"]
                        except (json.JSONDecodeError, KeyError, TypeError) as exc:
                            raise ValueError(
                                f"audit log {path} is corrupt; refusing to fork the chain"
                            ) from exc

    def append(self, *, destination: str, asset: str, amount: str, memo: str,
               approved: bool, reasons: list[str], request_hash: str,
               now: float | None = None) -> dict:
        payload = {
            "ts": int(time.time() if now is None else now),
            "destination": destination,
            "asset": asset,
            "amount": amount,
            "memo": memo,
            "approved": approved,
            "reasons": reasons,
            "request_hash": request_hash,
            "prev_hash": self._prev,
        }
        payload["entry_hash"] = _entry_hash(self._prev, payload)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, sort_keys=True) + "\n")
        self._prev = payload["entry_hash"]
        return payload


def verify(path: str) -> tuple[bool, int, str]:
    """Return (ok, entries, error). Recomputes the full hash chain."""
    prev = GENESIS
    count = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                return False, count + 1, f"invalid JSON at entry {count + 1}"
            if not isinstance(entry, dict):
                return False, count + 1, f"entry {count + 1} is not an object"
            count += 1
            if entry.get("prev_hash") != prev:
                return False, count, f"prev_hash mismatch at entry {count}"
            claimed = entry.pop("entry_hash", None)
            if _entry_hash(prev, entry) != claimed:
                return False, count, f"entry_hash mismatch at entry {count}"
            prev = claimed
    return True, count, ""
