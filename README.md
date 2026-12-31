# OrbitPay Guard — spending-policy guard for AI-agent payments on Stellar

**▶ Live demo (no install): https://strongerma69.github.io/orbitpay-guard/**
· **🎥 Demo video: https://youtu.be/s90Um0rF-WE**
· **⛓️ Testnet payment proof:** [c6062ff1…35a0e](https://stellar.expert/explorer/testnet/tx/c6062ff160d3b3c380e825cc47f15490b991843e0b697da14c25f07b7eb35a0e)
· **📜 Soroban contract:** [CCMFYPKX…KPKC3](https://lab.stellar.org/r/testnet/contract/CCMFYPKXYYJJY6OP25XC2FNZKTFM3PKEPVFP6DMEHYP7WSI2UA5KPKC3)

![OrbitPay Guard demo](demo-assets/orbitpay-ui.png)

**30-second judge check:** open the live demo → *Denied: 999 XLM* (over cap,
never signed) → *Approved: 1.5 XLM* → *Stranger destination* → *Frozen*.
Then verify the testnet tx and the contract's approved/denied `authorize`
txs linked below. Everything claimed here is linked; limits are stated in
[SECURITY.md](SECURITY.md).

**Problem.** AI agents are getting wallets (x402 / agent payments shipped on Stellar in 2026), but a raw signing key means one prompt-injection or bug can drain the account. Humans set budgets; agents must obey them *before* signing.

**What this does.** OrbitPay Guard sits between an agent's payment intent and the Stellar transaction builder. Every payment request is evaluated against a human-set policy:

- **Allowlist** — only pre-approved destination accounts can be paid.
- **Per-transaction cap** and **24h daily cap** (XLM, fixed window from policy start).
- **Memo required** (max 28 bytes, Stellar text-memo limit) so every payment is auditable.
- **Emergency freeze** — a human kill-switch (`frozen=True`) that denies everything.
- **Fail-closed validation** — bad StrKey checksums, NaN/Infinity amounts, and sub-stroop precision are denied, never rounded.
- **x402 adapter** (`x402_guard.py`) — checks an HTTP 402 payment requirement against caps before any authorization is signed.
- **Two-phase budget** — daily budget commits only after Horizon confirms, so failed submissions never eat the budget.
- Denials return explicit machine-readable reasons (`exceeds_per_tx_cap`, `destination_not_allowlisted`, …) plus a SHA-256 `request_hash` for audit logs. A denied request never consumes daily budget and is never signed.

Only an approved request is built, signed, and submitted via the official `stellar-sdk`, then verified back through Horizon.

**Who it is for.** Anyone letting an AI agent pay for APIs, data, or services on Stellar — freelancers, indie builders, and agent-platform developers who need a hard spending ceiling an agent cannot talk its way past.

## Interactive demo (browser, no install)

Live at **https://strongerma69.github.io/orbitpay-guard/** (GitHub Pages
from `main` / `docs`), or open [`docs/index.html`](docs/index.html) locally.

Try the presets: **Denied 999 XLM** (over the 5 XLM per-tx cap),
**Approved 1.5 XLM**, **Stranger destination**, **No memo**, **Frozen**. The page mirrors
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

Policy check without touching the network (allowlist defaults to the demo
merchant only, so strangers deny; override with `--allowlist G...,G...`):

```bash
PYTHONPATH=src python -m orbitpay_guard.cli check GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR 1.5 --memo "invoice 42"
PYTHONPATH=src python -m orbitpay_guard.cli check GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR 999 --memo "invoice 42"  # denied, exit 2
```

Verify any testnet transaction:

```bash
PYTHONPATH=src python -m orbitpay_guard.cli verify <tx_hash>
```

Tests (32 Python tests + 16 browser-mirror tests + 1 Rust contract test):

```bash
pip install pytest  # test-only; not in requirements.txt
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
Not yet built: mainnet mode (deliberately opt-in only), real users/traction. Built in v2: multi-asset (XLM/USDC) caps, tamper-evident audit log, Soroban SpendingGuard contract on testnet (see below). Built in v3: emergency freeze, fail-closed StrKey/amount validation, two-phase budget commit, x402 payment-requirement adapter, SECURITY.md threat model. Built in v4 (local, pending push): malformed-input hardening (non-string memo, bool/underscore/huge amounts, non-dict x402, corrupt audit log all deny instead of crashing), commit cannot exceed the daily cap, bogus network/allowlist rejected at construction, browser/Python request-hash parity for non-ASCII memos. Secrets are read from `STELLAR_SECRET` env only and never logged or committed.

Built for Stellar Hacks: Full Orbit. MIT license.

## Market, pricing hypothesis, roadmap

**Who pays.** The buyer is not the agent — it is the human or platform
accountable for the agent's wallet: indie builders running paid-API agents,
freelancers letting an agent buy data/credits, and agent platforms that
must answer "what is the most this agent can lose in a day?" Stellar
shipped agentic payments (x402) in 2026; every auto-paying agent needs a
ceiling that a prompt injection cannot negotiate with. That ceiling is a
small, embeddable library — not another wallet.

**Pricing hypothesis (unvalidated, no users claimed).** Open-source core
(MIT, this repo) for adoption; paid hosted signing-service tier for teams
that want the guard to hold the key, enforce policy server-side, and keep
the audit trail — priced per guarded wallet/month. The free library is the
distribution channel; custody-grade enforcement is the product.

**Roadmap.** (1) Signing-service mode — agent holds no key, guard signs
only approved requests. (2) Smart-account session keys with on-chain
policy (caps/allowlist/expiry/auto-revoke), this Soroban contract as
registry of record. (3) x402 facilitator integration with budget committed
on settlement. Current limits are stated plainly in
[SECURITY.md](SECURITY.md): today this is a pre-signing policy layer, and a
raw key holder who bypasses it can still sign.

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
- Test suites run with the two commands above (no network, no secrets).

## Judging criteria mapping

| Criterion | Evidence |
|---|---|
| Working (30) | Live testnet payment tx + deployed Soroban contract with approved/denied invoke txs + interactive browser demo + YouTube demo |
| Innovation (25) | Pre-signing policy guard for AI-agent wallets: allowlist, per-tx/daily and per-asset caps, freeze kill-switch, x402 402-requirement adapter, machine-readable denials, hash-chain audit, on-chain policy registry |
| Market fit (25) | Agent payments (x402) need hard spending ceilings; drop-in integration example, pricing hypothesis and roadmap below; no users claimed |
| Code quality (20) | 32 Python tests + 16 browser-mirror tests + Rust contract test, SECURITY.md threat model, MIT, honest status |
