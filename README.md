# OrbitPay Guard — spending-policy guard for AI-agent payments on Stellar

**Problem.** AI agents are getting wallets (x402 / agent payments shipped on Stellar in 2026), but a raw signing key means one prompt-injection or bug can drain the account. Humans set budgets; agents must obey them *before* signing.

**What this does.** OrbitPay Guard sits between an agent's payment intent and the Stellar transaction builder. Every payment request is evaluated against a human-set policy:

- **Allowlist** — only pre-approved destination accounts can be paid.
- **Per-transaction cap** and **rolling 24h daily cap** (XLM).
- **Memo required** (max 28 bytes, Stellar text-memo limit) so every payment is auditable.
- Denials return explicit machine-readable reasons (`exceeds_per_tx_cap`, `destination_not_allowlisted`, …) plus a SHA-256 `request_hash` for audit logs. A denied request never consumes daily budget and is never signed.

Only an approved request is built, signed, and submitted via the official `stellar-sdk`, then verified back through Horizon.

**Who it is for.** Anyone letting an AI agent pay for APIs, data, or services on Stellar — freelancers, indie builders, and agent-platform developers who need a hard spending ceiling an agent cannot talk its way past.

## How to run

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m orbitpay_guard.cli demo
```

The demo needs **no secrets and no real funds**: it generates two ephemeral testnet accounts, funds them with Friendbot, shows an over-cap payment being refused before signing, then submits a compliant 1.5 XLM testnet payment and verifies it on Horizon.

Policy check without touching the network:

```bash
PYTHONPATH=src python -m orbitpay_guard.cli check G...DESTINATION 1.5 --memo "invoice 42"
```

Verify any testnet transaction:

```bash
PYTHONPATH=src python -m orbitpay_guard.cli verify <tx_hash>
```

Tests (7 policy tests: allowlist, caps, daily accumulation, memo rules, bad amounts, denial budget):

```bash
PYTHONPATH=src python -m pytest -q
```

## Live testnet proof

- Transaction: `c6062ff160d3b3c380e825cc47f15490b991843e0b697da14c25f07b7eb35a0e`
- Explorer: https://stellar.expert/explorer/testnet/tx/c6062ff160d3b3c380e825cc47f15490b991843e0b697da14c25f07b7eb35a0e
- Ledger 6535584, payment 1.5 XLM, memo `orbitpay demo`, Horizon `successful: true`
- Agent account: `GBI4UEL6PBGICRBKHR46X262KOXP52KOBFFAXS33ASS4QKCN2YPZSTSP`
- Merchant account: `GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR`

## Honest status

Working: policy engine + tests, testnet payment submission and Horizon verification, CLI (`demo` / `check` / `verify`).
Not yet built: mainnet mode (deliberately opt-in only), multi-asset (USDC) caps, persistent audit store, Soroban escrow contract. Secrets are read from `STELLAR_SECRET` env only and never logged or committed.

Built for Stellar Hacks: Full Orbit. MIT license.
