"""Drop-in guard for any agent framework (LangChain/CrewAI/AutoGen/custom).

Wrap the agent's payment tool: the LLM proposes, OrbitPay Guard disposes.
A denied decision is returned to the agent as a machine-readable reason it
can explain, instead of a signed transaction it cannot undo.
"""
from decimal import Decimal
from orbitpay_guard.policy import AssetCaps, MultiAssetPolicy, evaluate_asset
from orbitpay_guard.audit import AuditLog

MERCHANT = "GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR"  # demo merchant (testnet proof); replace with yours

policy = MultiAssetPolicy(
    allowlist={MERCHANT},
    caps={
        "XLM": AssetCaps(Decimal("5"), Decimal("20")),    # per-tx / per-day
        "USDC": AssetCaps(Decimal("10"), Decimal("25")),
    },
)
audit = AuditLog("orbitpay-audit.jsonl")  # tamper-evident hash chain

def guarded_pay(destination: str, asset: str, amount: str, memo: str) -> dict:
    """Agent payment tool. Only approved requests may proceed to signing."""
    # Two-phase: approve without consuming budget; call
    # policy.commit(asset, amount) only after Horizon confirms settlement.
    decision = evaluate_asset(policy, destination, asset, amount, memo, commit=False)
    audit.append(destination=destination, asset=asset, amount=amount, memo=memo,
                 approved=decision.approved, reasons=decision.reasons,
                 request_hash=decision.request_hash)
    if not decision.approved:
        return {"status": "denied", "reasons": decision.reasons,
                "request_hash": decision.request_hash}
    # Approved: hand off to stellar-sdk signing/submission here.
    return {"status": "approved", "request_hash": decision.request_hash}

if __name__ == "__main__":
    print(guarded_pay(MERCHANT, "XLM", "999", "invoice 42"))   # denied: cap
    print(guarded_pay(MERCHANT, "USDC", "9.5", "api credits"))  # approved
