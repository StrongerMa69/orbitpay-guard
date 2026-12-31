"""Thin Stellar testnet client built on the official stellar-sdk.

Secrets are read from the environment only (STELLAR_SECRET) and are never
written to disk, logs, or the audit trail. The demo generates ephemeral
testnet accounts funded by Friendbot, so no real funds are ever involved.
"""
from __future__ import annotations
import os, requests
from stellar_sdk import Keypair, Network, Server, TransactionBuilder, Asset, TextMemo

HORIZON_TESTNET = "https://horizon-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"

def fund_testnet_account(public_key: str) -> dict:
    r = requests.get(FRIENDBOT, params={"addr": public_key}, timeout=30)
    r.raise_for_status()
    return r.json()

def load_keypair_from_env() -> Keypair:
    secret = os.environ.get("STELLAR_SECRET", "")
    if not secret:
        raise RuntimeError("STELLAR_SECRET env var is required (testnet secret, never commit it)")
    return Keypair.from_secret(secret)

def send_payment(source: Keypair, destination: str, amount_xlm: str, memo: str) -> dict:
    # Fail closed instead of silently truncating the memo (which would make
    # the on-chain memo differ from the policy-approved request hash).
    from .policy import is_valid_stellar_account
    if not is_valid_stellar_account(destination):
        raise ValueError("destination is not a valid Stellar account")
    if not isinstance(memo, str) or len(memo.encode()) > 28:
        raise ValueError("memo must be a string of at most 28 bytes")
    server = Server(HORIZON_TESTNET)
    account = server.load_account(source.public_key)
    tx = (TransactionBuilder(account, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
          .append_payment_op(destination, Asset.native(), amount_xlm)
          .add_memo(TextMemo(memo))
          .set_timeout(60).build())
    tx.sign(source)
    resp = server.submit_transaction(tx)
    return {"hash": resp["hash"], "ledger": resp["ledger"],
            "source": source.public_key, "destination": destination,
            "amount_xlm": amount_xlm, "memo": memo,
            "explorer": f"https://stellar.expert/explorer/testnet/tx/{resp['hash']}"}

def verify_payment(tx_hash: str) -> dict:
    r = requests.get(f"{HORIZON_TESTNET}/transactions/{tx_hash}", timeout=30)
    r.raise_for_status(); data = r.json()
    ops = requests.get(f"{HORIZON_TESTNET}/transactions/{tx_hash}/operations", timeout=30).json()
    return {"hash": data["hash"], "successful": data["successful"],
            "ledger": data["ledger"], "memo": data.get("memo", ""),
            "operations": [{"type": o["type"], "amount": o.get("amount"),
                            "to": o.get("to")} for o in ops["_embedded"]["records"]]}
