"""x402 adapter: check an HTTP 402 payment requirement against policy.

x402 lets an API answer ``402 Payment Required`` with machine-readable
``accepts`` entries; on Stellar the ``exact`` scheme names scheme, network
(``stellar:testnet``), atomic ``amount``, token-contract ``asset`` and
``payTo``. An autonomous agent that auto-pays those responses needs a hard
ceiling *before* it signs an authorization entry — that check is this
module. It is a policy adapter only: it never signs, submits, or talks to a
facilitator, and unknown assets/networks are denied fail-closed.

Asset identity is explicit: pass ``asset_symbols`` mapping the token
contract id (or ``"native"``) to the symbol your caps govern, e.g.
``{"native": "XLM", "CBIELTK6...": "USDC"}``. Atomic amounts use 7 decimals
on Stellar, so ``"15000000"`` is 1.5 units.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from .policy import Decision, MultiAssetPolicy, asset_request_hash, evaluate_asset

_NETWORK_FOR_POLICY = {
    "testnet": {"stellar:testnet", "stellar-testnet"},
    "mainnet": {"stellar:pubnet", "stellar:mainnet", "stellar-mainnet"},
}
ATOMIC_DECIMALS = 7


def _atomic_to_units(amount: str) -> str | None:
    if isinstance(amount, bool) or not isinstance(amount, (str, int)):
        return None
    try:
        atomic = Decimal(amount)
    except (InvalidOperation, ValueError):
        return None
    if not atomic.is_finite() or atomic != atomic.to_integral_value():
        return None
    units = atomic / Decimal(10 ** ATOMIC_DECIMALS)
    return format(units.normalize(), "f")


def evaluate_x402(policy: MultiAssetPolicy, requirement: dict,
                  asset_symbols: dict[str, str], memo: str = "x402 payment",
                  commit: bool = False) -> Decision:
    """Approve/deny one x402 ``accepts`` entry. Defaults to commit=False:
    budget is consumed via ``policy.commit`` only after settlement confirms.
    """
    if not isinstance(requirement, dict):
        return Decision(False, ["x402_requirement_invalid"],
                        asset_request_hash("", "", "", memo if isinstance(memo, str) else ""))
    if not isinstance(asset_symbols, dict):
        asset_symbols = {}
    destination = str(requirement.get("payTo", ""))
    raw_asset = str(requirement.get("asset", ""))
    symbol = str(asset_symbols.get(raw_asset, "")).upper()
    units = _atomic_to_units(requirement.get("amount",
                                               requirement.get("maxAmountRequired", "")))
    rh = asset_request_hash(destination, symbol or raw_asset, units or "", memo)

    if requirement.get("scheme", "exact") != "exact":
        return Decision(False, ["x402_scheme_not_supported"], rh)
    allowed_networks = _NETWORK_FOR_POLICY.get(policy.network, set())
    if str(requirement.get("network", "")) not in allowed_networks:
        return Decision(False, ["x402_network_mismatch"], rh)
    if not symbol:
        return Decision(False, ["asset_not_allowed"], rh)
    if units is None:
        return Decision(False, ["amount_not_a_number"], rh)
    return evaluate_asset(policy, destination, symbol, units, memo, commit=commit)
