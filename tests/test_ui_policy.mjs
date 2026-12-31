// Node tests for the browser policy mirror: node tests/test_ui_policy.mjs
import assert from "node:assert";
import { evaluatePolicy, requestHash } from "../docs/policy.js";
const DEST = "G" + "A".repeat(55);
const pol = (kw = {}) => ({ allowlist: [DEST], maxPerTxXlm: 5, maxPerDayXlm: 20, requireMemo: true, spentTodayXlm: 0, ...kw });
assert.equal(evaluatePolicy(pol(), DEST, "1.5", "invoice 42").approved, true);
assert.ok(evaluatePolicy(pol(), "G" + "B".repeat(55), "1", "x").reasons.includes("destination_not_allowlisted"));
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
console.log("ui policy tests: 10 passed, hash", h.slice(0, 12));
