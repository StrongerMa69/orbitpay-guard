# OrbitPay Guard — spending-policy guard for AI-agent payments on Stellar

**Problem.** AI agents are getting wallets (x402 / agent payments shipped on Stellar in 2026), but a raw signing key means one prompt-injection or bug can drain the account. Humans set budgets; agents must obey them *before* signing.

**What this does.** OrbitPay Guard sits between an agent's payment intent and the Stellar transaction builder. Every payment request is evaluated against a human-set policy:

- **Allowlist** — only pre-approved destination accounts can be paid.
- **Per-transaction cap** and **rolling 24h daily cap** (XLM).
- **Memo required** (max 28 bytes, Stellar text-memo limit) so every payment is auditable.
- Denials return explicit machine-readable reasons (`exceeds_per_tx_cap`, `destination_not_allowlisted`, …) plus a SHA-256 `request_hash` for audit logs. A denied request never consumes daily budget and is never signed.

Only an approved request is built, signed, and submitted via the official `stellar-sdk`, then verified back through Horizon.

**Who it is for.** Anyone letting an AI agent pay for APIs, data, or services on Stellar — freelancers, indie builders, and agent-platform developers who need a hard spending ceiling an agent cannot talk its way past.

## Interactive demo (browser, no install)

Open [`docs/index.html`](docs/index.html) in any browser (or serve the folder:
`python3 -m http.server -d docs 8000`). It is GitHub Pages-ready
(Settings → Pages → deploy from `main` / `docs`).

Try the presets: **Denied 999 XLM** (over the 5 XLM per-tx cap),
**Approved 1.5 XLM**, **Stranger destination**, **No memo**. The page mirrors
`policy.py` exactly — same checks, same machine-readable reason codes, same
SHA-256 request hash — and shows the daily-budget bar (denials never consume
budget). It is a simulation only: nothing is signed in the browser; the real
testnet transaction proof is below.

Demo screenshot + short video (denied 999 XLM → approved 1.5 XLM → testnet
tx) are attached to the DoraHacks submission; regenerate the frames locally
with `python3 demo-assets/render_demo.py`.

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

Tests (13 Python tests + 10 browser-mirror tests + 1 Rust contract test):

```bash
PYTHONPATH=src python -m pytest -q
node tests/test_ui_policy.mjs
```

## Live testnet proof

- Transaction: `c6062ff160d3b3c380e825cc47f15490b991843e0b697da14c25f07b7eb35a0e`
- Explorer: https://stellar.expert/explorer/testnet/tx/c6062ff160d3b3c380e825cc47f15490b991843e0b697da14c25f07b7eb35a0e
- Ledger 6535584, payment 1.5 XLM, memo `orbitpay demo`, Horizon `successful: true`
- Agent account: `GBI4UEL6PBGICRBKHR46X262KOXP52KOBFFAXS33ASS4QKCN2YPZSTSP`
- Merchant account: `GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR`

## Honest status

Working: policy engine + tests, interactive browser UI demo (`docs/`), testnet payment submission and Horizon verification, CLI (`demo` / `check` / `verify`).
Not yet built: mainnet mode (deliberately opt-in only), real users/traction. Built in v2: multi-asset (XLM/USDC) caps, tamper-evident audit log, Soroban SpendingGuard contract on testnet (see below). Secrets are read from `STELLAR_SECRET` env only and never logged or committed.

Built for Stellar Hacks: Full Orbit. MIT license.

## Architecture

```mermaid
flowchart LR
    A[AI agent / LLM tool call] --> B{OrbitPay Guard policy}
    B -->|denied: machine-readable reasons| A
    B -->|approved| C[stellar-sdk build + sign]
    C --> D[Stellar network]
    B --> E[Tamper-evident audit log<br/>SHA-256 hash chain]
    F[Human admin] -->|caps + allowlist| G[Soroban SpendingGuard contract]
    B -.->|authorize destination, amount| G
    G -->|approved / denied event| E
```

Defense in depth: the off-chain policy stops a bad payment before signing;
the on-chain Soroban contract is the human-set policy registry of record, so
caps and allowlist cannot be talked past by a prompt-injected agent.

## Soroban contract (testnet, live)

`contracts/spending_guard` — admin-set per-tx/daily caps + destination
allowlist; `authorize(destination, amount)` records the outcome on-chain,
emits `approved`/`denied` events, and denied requests never consume the
daily budget.

- Contract ID: `CCMFYPKXYYJJY6OP25XC2FNZKTFM3PKEPVFP6DMEHYP7WSI2UA5KPKC3`
- Lab: https://lab.stellar.org/r/testnet/contract/CCMFYPKXYYJJY6OP25XC2FNZKTFM3PKEPVFP6DMEHYP7WSI2UA5KPKC3
- Deploy tx: `d6a3534d16922683d344b19ef7d7af3d0737b799c88cb8f8cefcd35e8a073ed9`
- Approved `authorize` 1.5 XLM → `true`, event `approved`:
  https://stellar.expert/explorer/testnet/tx/4725618d97c20ff339338465397cf1d688c0784341a84021ffe0e7f13e335e67
- Denied `authorize` 999 XLM → `false`, event `denied`, budget untouched:
  https://stellar.expert/explorer/testnet/tx/c9c3a843d5164c17398d49b14e68895e1b5a3f440ad3a229685e18b1dc8601c3
- On-chain stats after both calls: `stats = [1, 1]`, `spent_today = 15000000` stroops
- Build/test: `cd contracts/spending_guard && cargo test && stellar contract build`
  (wasm 4,329 bytes optimized, 8 exported functions)

## Multi-asset caps + audit log (v2)

- Per-asset caps: XLM and USDC budgets are independent; unknown assets are
  denied fail-closed (`asset_not_allowed`).
- Every decision is appended to a tamper-evident JSONL audit log with a
  SHA-256 hash chain (`orbitpay_guard/audit.py`); editing history breaks
  `verify()`.
- Agent-framework drop-in: `examples/agent_integration.py` wraps any agent
  payment tool in ~10 lines (LangChain/CrewAI/AutoGen/custom).
- CI: `.github/workflows/tests.yml` runs Python + browser-mirror tests.

## Judging criteria mapping

| Criterion | Evidence |
|---|---|
| Working (30) | Live testnet payment tx + deployed Soroban contract with approved/denied invoke txs + interactive browser demo + YouTube demo |
| Innovation (25) | Pre-signing policy guard for AI-agent wallets: allowlist, per-tx/daily and per-asset caps, machine-readable denials, on-chain policy registry |
| Market fit (25) | Agent payments (x402) need hard spending ceilings; drop-in integration example for agent frameworks |
| Code quality (20) | 13 Python tests + 10 browser-mirror tests + Rust contract test, CI workflow, MIT, honest status |
