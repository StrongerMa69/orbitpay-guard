# Security model — what OrbitPay Guard does and does not stop

OrbitPay Guard is a **pre-signing policy layer**, not custody. Read this
before trusting it with real funds.

## Threats it stops

| Threat | How |
|---|---|
| Prompt-injected agent tries to drain the wallet in one payment | Per-transaction cap denies before signing; denial is machine-readable, budget untouched |
| Agent pays an attacker-supplied / hallucinated destination | Allowlist + StrKey checksum validation, fail-closed |
| Slow drain via many small payments | 24h daily cap per asset (fixed window) |
| Agent pays in an unexpected asset | Unknown assets denied (`asset_not_allowed`) |
| x402 endpoint quotes an inflated price | `x402_guard` checks the 402 requirement against caps before any authorization is signed |
| Human spots abuse and wants everything stopped now | `frozen=True` emergency stop denies every request |
| History rewritten after an incident | SHA-256 hash-chain audit log; `verify()` breaks on any edit |
| Failed submission eats the daily budget | Two-phase accounting: budget commits only after Horizon confirms |

## Threats it does NOT stop (honest limits)

- **A raw key holder who bypasses the guard.** If the agent process holds
  the secret key, code that skips OrbitPay Guard can sign anything. The
  Soroban contract is an authorization *registry* — `authorize()` records
  and emits events, it does not custody or move funds. Real enforcement
  needs the key held by the guard (signing service / smart-account session
  keys with on-chain policy), which is the roadmap item below, not a claim
  about the current build.
- **A compromised human admin.** Whoever sets caps/allowlist (or the
  contract admin) can raise them. Protect that key separately.
- **Fraud by an allowlisted merchant.** Allowlisting is trust; the guard
  limits amount and frequency, not merchant honesty.
- **Fixed-window boundary.** The daily cap resets all at once 24h after
  policy start (contract: UTC day bucket), so up to 2x the daily cap can
  pass across a boundary. It is not a true rolling window yet.
- **Two-phase race.** `evaluate(commit=False)` does not reserve budget;
  concurrent approvals can together exceed the daily cap before either
  commits. `commit()` now refuses to exceed the cap, but a reservation
  API is still roadmap. Run one guarded payer per policy instance.
- **Audit tail truncation.** The hash chain detects edits/deletions in
  the middle, not truncation of the last entries; anchor the head hash
  externally for that.
- **Contract `authorize()` is unauthenticated** (any caller can record
  authorizations and consume the on-chain daily budget — griefing, not
  theft; it moves no funds). Caller auth is a redeploy item, stated
  here rather than silently patched over the deployed proof.
- **Mainnet safety.** Default network is testnet; mainnet is opt-in only
  and unaudited. No real users or funds are claimed.

## Roadmap to hard enforcement

1. Signing-service mode: agent holds no key; guard signs only approved
   requests (this repo's policy + audit log become the gate).
2. Smart-account session keys: on-chain policy (caps, allowlist, expiry,
   auto-revoke on violation) enforced by Soroban auth, with this contract
   as the policy registry of record.
3. x402 facilitator integration: policy check inside the payment flow,
   budget committed on settlement confirmation.

Secrets are read from the `STELLAR_SECRET` environment variable only and
are never logged or committed. Report issues via GitHub issues on this repo.
