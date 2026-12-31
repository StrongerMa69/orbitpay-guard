"""Spending-policy engine for AI-agent Stellar payments.

An agent never signs blindly: every payment request is checked against a
human-set policy (allowlist, per-transaction cap, rolling daily cap, memo
requirement, emergency freeze) before any transaction is built. Denials are
explicit and machine-readable so an agent can explain itself instead of
retrying. Validation is fail-closed: malformed destinations (including bad
StrKey checksums), non-finite amounts, and amounts finer than one stroop
(7 decimal places) are denied, never rounded or waved through.

Budget accounting is two-phase. ``evaluate(..., commit=False)`` approves
without consuming the daily budget; the caller commits with
``policy.commit(amount)`` only after Horizon confirms the transaction, so a
failed submission never eats the agent's budget.
"""
from __future__ import annotations
import base64, hashlib, json, time
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

STROOPS_PER_UNIT = Decimal(10_000_000)

def _crc16_xmodem(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc

def is_valid_stellar_account(address: str) -> bool:
    """True only for a G... StrKey with correct version byte and CRC16."""
    if not isinstance(address, str) or len(address) != 56 or not address.startswith("G"):
        return False
    try:
        raw = base64.b32decode(address)
    except Exception:
        return False
    if len(raw) != 35 or raw[0] != 48:  # 48 = account-id version byte
        return False
    return _crc16_xmodem(raw[:-2]).to_bytes(2, "little") == raw[-2:]

MAX_AMOUNT = Decimal(10) ** 12  # far above any Stellar supply; stops exponent DoS

def _parse_amount(amount: str) -> tuple[Decimal | None, list[str]]:
    if isinstance(amount, bool) or not isinstance(amount, (str, int, Decimal)):
        return None, ["amount_not_a_number"]
    if isinstance(amount, str) and ("_" in amount or amount.strip() != amount):
        return None, ["amount_not_a_number"]
    try:
        amt = Decimal(amount)
    except (InvalidOperation, ValueError):
        return None, ["amount_not_a_number"]
    if not amt.is_finite():
        return None, ["amount_not_finite"]
    if abs(amt) > MAX_AMOUNT:
        return None, ["amount_too_large"]
    reasons: list[str] = []
    if amt <= 0:
        reasons.append("amount_must_be_positive")
    scaled = amt * STROOPS_PER_UNIT
    if scaled != scaled.to_integral_value():
        reasons.append("amount_too_precise_max_7_decimals")
    return amt, reasons

def _validate_policy_fields(allowlist, network) -> None:
    if network not in ("testnet", "mainnet"):
        raise ValueError("network must be 'testnet' or 'mainnet'")
    for entry in allowlist:
        if not is_valid_stellar_account(entry):
            raise ValueError(f"allowlist entry is not a valid Stellar account: {entry!r}")

def _check_caps(max_per_tx: Decimal, max_per_day: Decimal) -> None:
    for cap in (max_per_tx, max_per_day):
        if not isinstance(cap, Decimal) or not cap.is_finite() or cap <= 0:
            raise ValueError("caps must be positive finite Decimals")
    if max_per_tx > max_per_day:
        raise ValueError("per-transaction cap cannot exceed daily cap")

@dataclass
class Policy:
    allowlist: set[str]
    max_per_tx_xlm: Decimal = Decimal("5")
    max_per_day_xlm: Decimal = Decimal("20")
    require_memo: bool = True
    network: str = "testnet"          # mainnet must be opted into explicitly
    frozen: bool = False              # human emergency stop: deny everything
    spent_today_xlm: Decimal = Decimal("0")
    day_start_epoch: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        _check_caps(self.max_per_tx_xlm, self.max_per_day_xlm)
        _validate_policy_fields(self.allowlist, self.network)
        if not isinstance(self.spent_today_xlm, Decimal) \
                or not self.spent_today_xlm.is_finite() or self.spent_today_xlm < 0:
            raise ValueError("spent_today_xlm must be a non-negative finite Decimal")

    def _roll_day(self, now: float) -> None:
        if now - self.day_start_epoch >= 86400:
            self.spent_today_xlm = Decimal("0"); self.day_start_epoch = now

    def commit(self, amount: str) -> None:
        """Consume daily budget. Call only after Horizon confirms success."""
        amt, reasons = _parse_amount(amount)
        if amt is None or reasons:
            raise ValueError(f"cannot commit invalid amount {amount!r}: {reasons}")
        self._roll_day(time.time())
        if self.spent_today_xlm + amt > self.max_per_day_xlm:
            raise ValueError("commit would exceed daily cap")
        self.spent_today_xlm += amt

@dataclass
class Decision:
    approved: bool
    reasons: list[str]
    request_hash: str

def request_hash(destination: str, amount: str, memo: str) -> str:
    payload = json.dumps(
        {"destination": destination if isinstance(destination, str) else "",
         "amount": amount if isinstance(amount, str) else str(amount),
         "memo": memo if isinstance(memo, str) else ""},
        sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()

def _shared_reasons(frozen, allowlist, destination, memo, require_memo):
    reasons: list[str] = []
    if frozen:
        reasons.append("policy_frozen")
    if not is_valid_stellar_account(destination):
        reasons.append("destination_invalid")
    elif destination not in allowlist:
        reasons.append("destination_not_allowlisted")
    if not isinstance(memo, str):
        reasons.append("memo_invalid")
        return reasons
    if require_memo and not memo.strip():
        reasons.append("memo_required")
    if len(memo.encode()) > 28:
        reasons.append("memo_too_long_max_28_bytes")
    return reasons

def _hash_memo(memo) -> str:
    return memo if isinstance(memo, str) else ""

def evaluate(policy: Policy, destination: str, amount: str, memo: str = "",
             now: float | None = None, commit: bool = True) -> Decision:
    now = time.time() if now is None else now
    policy._roll_day(now)
    rh = request_hash(destination, amount, _hash_memo(memo))
    amt, reasons = _parse_amount(amount)
    reasons += _shared_reasons(policy.frozen, policy.allowlist, destination,
                               memo, policy.require_memo)
    if amt is None:
        return Decision(False, reasons, rh)
    if amt > policy.max_per_tx_xlm:
        reasons.append("exceeds_per_tx_cap")
    if policy.spent_today_xlm + amt > policy.max_per_day_xlm:
        reasons.append("exceeds_daily_cap")
    approved = not reasons
    if approved and commit:
        policy.spent_today_xlm += amt
    return Decision(approved, reasons or ["approved"], rh)

# --- v2: multi-asset caps -------------------------------------------------
# Caps are per asset: an agent may spend at most X of XLM and Y of USDC per
# transaction/day. Unknown assets are denied by default (fail closed).

@dataclass
class AssetCaps:
    max_per_tx: Decimal
    max_per_day: Decimal
    spent_today: Decimal = Decimal("0")
    def __post_init__(self) -> None:
        _check_caps(self.max_per_tx, self.max_per_day)

@dataclass
class MultiAssetPolicy:
    allowlist: set[str]
    caps: dict[str, AssetCaps]          # e.g. {"XLM": ..., "USDC": ...}
    require_memo: bool = True
    network: str = "testnet"
    frozen: bool = False
    day_start_epoch: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        _validate_policy_fields(self.allowlist, self.network)
        if not self.caps:
            raise ValueError("caps must govern at least one asset")
        normalized: dict[str, AssetCaps] = {}
        for symbol, caps in self.caps.items():
            key = str(symbol).upper()
            if key in normalized:
                raise ValueError(f"duplicate asset caps for {key}")
            normalized[key] = caps
        self.caps = normalized

    def _roll_day(self, now: float) -> None:
        if now - self.day_start_epoch >= 86400:
            for c in self.caps.values():
                c.spent_today = Decimal("0")
            self.day_start_epoch = now

    def commit(self, asset: str, amount: str) -> None:
        caps = self.caps.get(asset.upper()) if isinstance(asset, str) else None
        if caps is None:
            raise ValueError(f"unknown asset {asset!r}")
        amt, reasons = _parse_amount(amount)
        if amt is None or reasons:
            raise ValueError(f"cannot commit invalid amount {amount!r}: {reasons}")
        self._roll_day(time.time())
        if caps.spent_today + amt > caps.max_per_day:
            raise ValueError("commit would exceed daily cap")
        caps.spent_today += amt

def asset_request_hash(destination: str, asset: str, amount: str, memo: str) -> str:
    payload = json.dumps(
        {"destination": destination if isinstance(destination, str) else "",
         "asset": asset if isinstance(asset, str) else "",
         "amount": amount if isinstance(amount, str) else str(amount),
         "memo": memo if isinstance(memo, str) else ""},
        sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()

def evaluate_asset(policy: MultiAssetPolicy, destination: str, asset: str,
                   amount: str, memo: str = "",
                   now: float | None = None, commit: bool = True) -> Decision:
    now = time.time() if now is None else now
    policy._roll_day(now)
    asset = asset.upper() if isinstance(asset, str) else ""
    rh = asset_request_hash(destination, asset, amount, _hash_memo(memo))
    caps = policy.caps.get(asset)
    if caps is None:
        return Decision(False, ["asset_not_allowed"], rh)
    amt, reasons = _parse_amount(amount)
    reasons += _shared_reasons(policy.frozen, policy.allowlist, destination,
                               memo, policy.require_memo)
    if amt is None:
        return Decision(False, reasons, rh)
    if amt > caps.max_per_tx:
        reasons.append("exceeds_per_tx_cap")
    if caps.spent_today + amt > caps.max_per_day:
        reasons.append("exceeds_daily_cap")
    approved = not reasons
    if approved and commit:
        caps.spent_today += amt
    return Decision(approved, reasons or ["approved"], rh)
