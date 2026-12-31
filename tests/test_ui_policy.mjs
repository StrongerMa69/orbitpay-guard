// Node tests for the browser policy mirror: node tests/test_ui_policy.mjs
import assert from "node:assert";
import { evaluatePolicy, requestHash } from "../docs/policy.js";
const DEST = "GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR";
const pol = (kw = {}) => ({ allowlist: [DEST], maxPerTxXlm: 5, maxPerDayXlm: 20, requireMemo: true, spentTodayXlm: 0, ...kw });
assert.equal(evaluatePolicy(pol(), DEST, "1.5", "invoice 42").approved, true);
assert.ok(evaluatePolicy(pol(), "GBI4UEL6PBGICRBKHR46X262KOXP52KOBFFAXS33ASS4QKCN2YPZSTSP", "1", "x").reasons.includes("destination_not_allowlisted"));
assert.ok(evaluatePolicy(pol(), DEST, "999", "x").reasons.includes("exceeds_per_tx_cap"));
const p = pol({ maxPerTxXlm: 10, maxPerDayXlm: 12 });
assert.equal(evaluatePolicy(p, DEST, "10", "a").approved, true);
assert.ok(evaluatePolicy(p, DEST, "5", "b").reasons.includes("exceeds_daily_cap"));
assert.ok(evaluatePolicy(pol(), DEST, "1", "").reasons.includes("memo_required"));
assert.ok(evaluatePolicy(pol(), DEST, "1", "x".repeat(29)).reasons.includes("memo_too_long_max_28_bytes"));
assert.deepEqual(evaluatePolicy(pol(), DEST, "lots", "x").reasons, ["amount_not_a_number"]);
const q = pol(); evaluatePolicy(q, DEST, "999", "x"); assert.equal(q.spentTodayXlm, 0);
const h = await requestHash(DEST, "1.5", "invoice 42");
assert.match(h, /^[0-9a-f]{64}$/);
assert.ok(evaluatePolicy(pol({ frozen: true }), DEST, "1", "x").reasons.includes("policy_frozen"));
assert.ok(evaluatePolicy(pol(), "G" + "A".repeat(55), "1", "x").reasons.includes("destination_invalid"));
assert.ok(evaluatePolicy(pol(), DEST, "0.00000001", "x").reasons.includes("amount_too_precise_max_7_decimals"));
assert.deepEqual(evaluatePolicy(pol(), DEST, "Infinity", "x").reasons, ["amount_not_finite"]);
assert.ok(evaluatePolicy(pol(), DEST, "1", null).reasons.includes("memo_invalid"));
// Non-ASCII memo hash must match Python json.dumps ensure_ascii payload.
import { createHash } from "node:crypto";
const pyPayload = '{"amount": "1.5", "destination": "' + DEST + '", "memo": "caf\\u00e9"}';
const expected = createHash("sha256").update(pyPayload).digest("hex");
assert.equal(await requestHash(DEST, "1.5", "café"), expected);
console.log("ui policy tests: 16 passed, hash", h.slice(0, 12));
