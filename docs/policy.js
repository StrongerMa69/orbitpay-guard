// Browser mirror of src/orbitpay_guard/policy.py — same checks, same reason codes.
// Simulation only: nothing is signed or submitted from this page.
export function evaluatePolicy(policy, destination, amount, memo = "") {
  const reasons = [];
  const amt = Number(amount);
  if (amount === "" || amount === null || Number.isNaN(amt)) {
    return { approved: false, reasons: ["amount_not_a_number"] };
  }
  if (amt <= 0) reasons.push("amount_must_be_positive");
  if (!policy.allowlist.includes(destination)) reasons.push("destination_not_allowlisted");
  if (amt > policy.maxPerTxXlm) reasons.push("exceeds_per_tx_cap");
  if (policy.spentTodayXlm + amt > policy.maxPerDayXlm) reasons.push("exceeds_daily_cap");
  if (policy.requireMemo && !memo.trim()) reasons.push("memo_required");
  if (new TextEncoder().encode(memo).length > 28) reasons.push("memo_too_long_max_28_bytes");
  const approved = reasons.length === 0;
  if (approved) policy.spentTodayXlm += amt;
  return { approved, reasons: approved ? ["approved"] : reasons };
}

export async function requestHash(destination, amount, memo) {
  // Same payload shape as Python: json.dumps({...}, sort_keys=True)
  const payload = `{"amount": ${JSON.stringify(String(amount))}, "destination": ${JSON.stringify(destination)}, "memo": ${JSON.stringify(memo)}}`;
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(payload));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
