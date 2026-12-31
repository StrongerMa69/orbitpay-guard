"""Spending-policy engine for AI-agent Stellar payments.

An agent never signs blindly: every payment request is checked against a
human-set policy (allowlist, per-transaction cap, rolling daily cap, memo
requirement) before any transaction is built. Denials are explicit and
machine-readable so an agent can explain itself instead of retrying.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import hashlib, json, time

@dataclass
class Policy:
    allowlist: set[str]
    max_per_tx_xlm: Decimal = Decimal("5")
    max_per_day_xlm: Decimal = Decimal("20")
    require_memo: bool = True
    network: str = "testnet"          # mainnet must be opted into explicitly
    spent_today_xlm: Decimal = Decimal("0")
    day_start_epoch: float = field(default_factory=time.time)

    def _roll_day(self, now: float) -> None:
        if now - self.day_start_epoch >= 86400:
            self.spent_today_xlm = Decimal("0"); self.day_start_epoch = now

@dataclass
class Decision:
    approved: bool
    reasons: list[str]
    request_hash: str

def request_hash(destination: str, amount: str, memo: str) -> str:
    payload = json.dumps({"destination": destination, "amount": amount, "memo": memo},
                         sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()

def evaluate(policy: Policy, destination: str, amount: str, memo: str = "",
             now: float | None = None) -> Decision:
    now = time.time() if now is None else now
    policy._roll_day(now)
    reasons: list[str] = []
    try:
        amt = Decimal(amount)
    except (InvalidOperation, ValueError):
        return Decision(False, ["amount_not_a_number"], request_hash(destination, amount, memo))
    if amt <= 0: reasons.append("amount_must_be_positive")
    if destination not in policy.allowlist: reasons.append("destination_not_allowlisted")
    if amt > policy.max_per_tx_xlm: reasons.append("exceeds_per_tx_cap")
    if policy.spent_today_xlm + amt > policy.max_per_day_xlm: reasons.append("exceeds_daily_cap")
    if policy.require_memo and not memo.strip(): reasons.append("memo_required")
    if len(memo.encode()) > 28: reasons.append("memo_too_long_max_28_bytes")
    approved = not reasons
    if approved:
        policy.spent_today_xlm += amt
    return Decision(approved, reasons or ["approved"], request_hash(destination, amount, memo))

# --- v2: multi-asset caps -------------------------------------------------
# Caps are per asset: an agent may spend at most X of XLM and Y of USDC per
# transaction/day. Unknown assets are denied by default (fail closed).

@dataclass
class AssetCaps:
    max_per_tx: Decimal
    max_per_day: Decimal
    spent_today: Decimal = Decimal("0")

@dataclass
class MultiAssetPolicy:
    allowlist: set[str]
    caps: dict[str, AssetCaps]          # e.g. {"XLM": ..., "USDC": ...}
    require_memo: bool = True
    network: str = "testnet"
    day_start_epoch: float = field(default_factory=time.time)

    def _roll_day(self, now: float) -> None:
        if now - self.day_start_epoch >= 86400:
            for c in self.caps.values():
                c.spent_today = Decimal("0")
            self.day_start_epoch = now

def asset_request_hash(destination: str, asset: str, amount: str, memo: str) -> str:
    payload = json.dumps(
        {"destination": destination, "asset": asset, "amount": amount, "memo": memo},
        sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()

def evaluate_asset(policy: MultiAssetPolicy, destination: str, asset: str,
                   amount: str, memo: str = "",
                   now: float | None = None) -> Decision:
    now = time.time() if now is None else now
    policy._roll_day(now)
    asset = asset.upper()
    rh = asset_request_hash(destination, asset, amount, memo)
    caps = policy.caps.get(asset)
    if caps is None:
        return Decision(False, ["asset_not_allowed"], rh)
    reasons: list[str] = []
    try:
        amt = Decimal(amount)
    except (InvalidOperation, ValueError):
        return Decision(False, ["amount_not_a_number"], rh)
    if amt <= 0: reasons.append("amount_must_be_positive")
    if destination not in policy.allowlist: reasons.append("destination_not_allowlisted")
    if amt > caps.max_per_tx: reasons.append("exceeds_per_tx_cap")
    if caps.spent_today + amt > caps.max_per_day: reasons.append("exceeds_daily_cap")
    if policy.require_memo and not memo.strip(): reasons.append("memo_required")
    if len(memo.encode()) > 28: reasons.append("memo_too_long_max_28_bytes")
    approved = not reasons
    if approved:
        caps.spent_today += amt
    return Decision(approved, reasons or ["approved"], rh)
