import json, os, tempfile
from decimal import Decimal
from orbitpay_guard.policy import AssetCaps, MultiAssetPolicy, evaluate_asset
from orbitpay_guard.audit import AuditLog, verify
DEST = "GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR"

def mpol():
    return MultiAssetPolicy(allowlist={DEST}, caps={
        "XLM": AssetCaps(Decimal("5"), Decimal("20")),
        "USDC": AssetCaps(Decimal("10"), Decimal("25")),
    })

def test_usdc_approved_within_caps():
    d = evaluate_asset(mpol(), DEST, "USDC", "9.5", "api credits")
    assert d.approved

def test_usdc_per_tx_cap():
    d = evaluate_asset(mpol(), DEST, "usdc", "10.01", "x")
    assert "exceeds_per_tx_cap" in d.reasons

def test_unknown_asset_denied_fail_closed():
    d = evaluate_asset(mpol(), DEST, "DOGE", "1", "x")
    assert not d.approved and d.reasons == ["asset_not_allowed"]

def test_asset_budgets_are_independent():
    p = mpol()
    assert evaluate_asset(p, DEST, "XLM", "5", "a").approved
    assert evaluate_asset(p, DEST, "USDC", "10", "b").approved
    assert p.caps["XLM"].spent_today == Decimal("5")
    assert p.caps["USDC"].spent_today == Decimal("10")

def test_usdc_daily_cap():
    p = mpol()
    assert evaluate_asset(p, DEST, "USDC", "10", "a").approved
    assert evaluate_asset(p, DEST, "USDC", "10", "b").approved
    d = evaluate_asset(p, DEST, "USDC", "6", "c")
    assert "exceeds_daily_cap" in d.reasons

def test_audit_hash_chain_and_tamper_detection():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "audit.jsonl")
        log = AuditLog(path)
        log.append(destination=DEST, asset="XLM", amount="999", memo="x",
                   approved=False, reasons=["exceeds_per_tx_cap"],
                   request_hash="a" * 64, now=1_700_000_000)
        log.append(destination=DEST, asset="USDC", amount="9.5", memo="api",
                   approved=True, reasons=["approved"],
                   request_hash="b" * 64, now=1_700_000_060)
        ok, count, err = verify(path)
        assert ok and count == 2 and err == ""
        # Reopening continues the chain instead of restarting it.
        log2 = AuditLog(path)
        log2.append(destination=DEST, asset="XLM", amount="1.5", memo="y",
                    approved=True, reasons=["approved"],
                    request_hash="c" * 64, now=1_700_000_120)
        ok, count, _ = verify(path)
        assert ok and count == 3
        # Tampering with history breaks verification.
        lines = open(path).read().splitlines()
        entry = json.loads(lines[0]); entry["amount"] = "1"
        lines[0] = json.dumps(entry, sort_keys=True)
        open(path, "w").write("\n".join(lines) + "\n")
        ok, _, err = verify(path)
        assert not ok and "mismatch" in err
