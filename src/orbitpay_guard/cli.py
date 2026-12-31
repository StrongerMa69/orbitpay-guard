"""CLI: python -m orbitpay_guard.cli demo | check | verify <hash>"""
from __future__ import annotations
import argparse, json, sys
from decimal import Decimal
from .policy import Policy, evaluate

# Demo merchant from the verified testnet proof. `check` allowlists ONLY this
# account unless --allowlist overrides it, so stranger destinations deny.
DEMO_MERCHANT = "GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR"

def cmd_check(args) -> int:
    allowlist = ({a.strip() for a in args.allowlist.split(",") if a.strip()}
                 if args.allowlist else {DEMO_MERCHANT})
    try:
        policy = Policy(allowlist=allowlist,
                        max_per_tx_xlm=Decimal(args.max_per_tx),
                        max_per_day_xlm=Decimal(args.max_per_day),
                        frozen=args.frozen)
    except Exception as exc:  # invalid caps/allowlist: deny cleanly, no traceback
        print(json.dumps({"approved": False, "reasons": ["policy_invalid"],
                          "error": str(exc)}, indent=2))
        return 2
    d = evaluate(policy, args.destination, args.amount, args.memo, commit=False)
    print(json.dumps({"approved": d.approved, "reasons": d.reasons,
                      "request_hash": d.request_hash,
                      "allowlist": sorted(allowlist)}, indent=2))
    return 0 if d.approved else 2

def cmd_demo(args) -> int:
    """End-to-end testnet proof with ephemeral Friendbot-funded accounts."""
    from stellar_sdk import Keypair
    from .stellar_client import fund_testnet_account, send_payment, verify_payment
    agent, merchant = Keypair.random(), Keypair.random()
    print(f"agent={agent.public_key}\nmerchant={merchant.public_key}")
    fund_testnet_account(agent.public_key); fund_testnet_account(merchant.public_key)
    policy = Policy(allowlist={merchant.public_key})
    # 1) A payment that violates policy is refused before signing.
    bad = evaluate(policy, merchant.public_key, "999", "over cap")
    print("over-cap decision:", json.dumps({"approved": bad.approved, "reasons": bad.reasons}))
    assert not bad.approved
    # 2) A compliant payment is approved (budget NOT yet consumed), signed,
    #    submitted, verified; budget commits only after Horizon confirms.
    ok = evaluate(policy, merchant.public_key, "1.5", "orbitpay demo", commit=False)
    print("compliant decision:", json.dumps({"approved": ok.approved, "reasons": ok.reasons,
                                             "request_hash": ok.request_hash}))
    assert ok.approved and policy.spent_today_xlm == Decimal("0")
    receipt = send_payment(agent, merchant.public_key, "1.5", "orbitpay demo")
    print("receipt:", json.dumps(receipt, indent=2))
    proof = verify_payment(receipt["hash"])
    print("horizon verify:", json.dumps(proof, indent=2))
    assert proof["successful"]
    policy.commit("1.5")
    print(f"budget committed after Horizon success: spent_today={policy.spent_today_xlm} XLM")
    return 0

def cmd_verify(args) -> int:
    from .stellar_client import verify_payment
    print(json.dumps(verify_payment(args.hash), indent=2)); return 0

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="orbitpay-guard")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="policy-check one payment (no network)")
    c.add_argument("destination"); c.add_argument("amount")
    c.add_argument("--memo", default=""); c.add_argument("--max-per-tx", default="5")
    c.add_argument("--max-per-day", default="20")
    c.add_argument("--allowlist", default="",
                   help="comma-separated allowlisted accounts (default: demo merchant only)")
    c.add_argument("--frozen", action="store_true", help="emergency stop: deny everything")
    c.set_defaults(fn=cmd_check)
    d = sub.add_parser("demo"); d.set_defaults(fn=cmd_demo)
    v = sub.add_parser("verify"); v.add_argument("hash"); v.set_defaults(fn=cmd_verify)
    args = p.parse_args(argv); return args.fn(args)

if __name__ == "__main__":
    sys.exit(main())
