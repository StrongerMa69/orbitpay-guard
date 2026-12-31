"""CLI: python -m orbitpay_guard.cli demo | check | verify <hash>"""
from __future__ import annotations
import argparse, json, sys
from decimal import Decimal
from .policy import Policy, evaluate

def cmd_check(args) -> int:
    policy = Policy(allowlist={args.destination},
                    max_per_tx_xlm=Decimal(args.max_per_tx),
                    max_per_day_xlm=Decimal(args.max_per_day))
    d = evaluate(policy, args.destination, args.amount, args.memo)
    print(json.dumps({"approved": d.approved, "reasons": d.reasons,
                      "request_hash": d.request_hash}, indent=2))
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
    # 2) A compliant payment is approved, signed, submitted, verified.
    ok = evaluate(policy, merchant.public_key, "1.5", "orbitpay demo")
    print("compliant decision:", json.dumps({"approved": ok.approved, "reasons": ok.reasons,
                                             "request_hash": ok.request_hash}))
    assert ok.approved
    receipt = send_payment(agent, merchant.public_key, "1.5", "orbitpay demo")
    print("receipt:", json.dumps(receipt, indent=2))
    proof = verify_payment(receipt["hash"])
    print("horizon verify:", json.dumps(proof, indent=2))
    assert proof["successful"]
    return 0

def cmd_verify(args) -> int:
    from .stellar_client import verify_payment
    print(json.dumps(verify_payment(args.hash), indent=2)); return 0

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="orbitpay-guard")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("destination"); c.add_argument("amount")
    c.add_argument("--memo", default=""); c.add_argument("--max-per-tx", default="5")
    c.add_argument("--max-per-day", default="20"); c.set_defaults(fn=cmd_check)
    d = sub.add_parser("demo"); d.set_defaults(fn=cmd_demo)
    v = sub.add_parser("verify"); v.add_argument("hash"); v.set_defaults(fn=cmd_verify)
    args = p.parse_args(argv); return args.fn(args)

if __name__ == "__main__":
    sys.exit(main())
