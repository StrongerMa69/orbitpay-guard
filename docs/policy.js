// Browser mirror of src/orbitpay_guard/policy.py — same checks, same reason codes.
// Simulation only: nothing is signed or submitted from this page.

const B32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
export function isValidStellarAccount(address) {
  if (typeof address !== "string" || address.length !== 56 || !address.startsWith("G")) return false;
  let bits = 0, value = 0; const bytes = [];
  for (const ch of address) {
    const idx = B32.indexOf(ch);
    if (idx < 0) return false;
    value = (value << 5) | idx; bits += 5;
    if (bits >= 8) { bytes.push((value >>> (bits - 8)) & 0xff); bits -= 8; }
  }
  if (bytes.length !== 35 || bytes[0] !== 48) return false;
  let crc = 0;
  for (const byte of bytes.slice(0, -2)) {
    crc ^= byte << 8;
    for (let i = 0; i < 8; i++) crc = (crc & 0x8000) ? ((crc << 1) ^ 0x1021) & 0xffff : (crc << 1) & 0xffff;
  }
  return (crc & 0xff) === bytes[33] && (crc >>> 8) === bytes[34];
}

export function evaluatePolicy(policy, destination, amount, memo = "") {
  const reasons = [];
  const amt = Number(amount);
  if (amount === "" || amount === null || Number.isNaN(amt)) {
    return { approved: false, reasons: ["amount_not_a_number"] };
  }
  if (!Number.isFinite(amt)) return { approved: false, reasons: ["amount_not_finite"] };
  if (amt <= 0) reasons.push("amount_must_be_positive");
  if (Math.abs(amt * 1e7 - Math.round(amt * 1e7)) > 1e-6) reasons.push("amount_too_precise_max_7_decimals");
  if (policy.frozen) reasons.push("policy_frozen");
  if (!isValidStellarAccount(destination)) reasons.push("destination_invalid");
  else if (!policy.allowlist.includes(destination)) reasons.push("destination_not_allowlisted");
  if (amt > policy.maxPerTxXlm) reasons.push("exceeds_per_tx_cap");
  if (policy.spentTodayXlm + amt > policy.maxPerDayXlm) reasons.push("exceeds_daily_cap");
  if (typeof memo !== "string") reasons.push("memo_invalid");
  else {
    if (policy.requireMemo && !memo.trim()) reasons.push("memo_required");
    if (new TextEncoder().encode(memo).length > 28) reasons.push("memo_too_long_max_28_bytes");
  }
  const approved = reasons.length === 0;
  if (approved) policy.spentTodayXlm += amt;
  return { approved, reasons: approved ? ["approved"] : reasons };
}

// Python json.dumps defaults to ensure_ascii=True (\uXXXX escapes);
// mirror that so non-ASCII memos hash identically in browser and Python.
const pyJsonString = (s) => JSON.stringify(String(s)).replace(
  /[\u007f-\uffff]/g, (ch) => "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0"));

export async function requestHash(destination, amount, memo) {
  // Same payload shape as Python: json.dumps({...}, sort_keys=True)
  const payload = `{"amount": ${pyJsonString(amount)}, "destination": ${pyJsonString(destination)}, "memo": ${pyJsonString(memo)}}`;
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(payload));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
