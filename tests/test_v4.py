"""v4 judge-audit hardening: malformed inputs deny, never crash."""
import os
import tempfile
from decimal import Decimal

import pytest

from orbitpay_guard.audit import AuditLog, verify
from orbitpay_guard.cli import main as cli_main
from orbitpay_guard.policy import (
    AssetCaps, MultiAssetPolicy, Policy, evaluate, evaluate_asset,
)
from orbitpay_guard.x402_guard import evaluate_x402

MERCHANT = "GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR"


def pol(**kw):
    return Policy(allowlist={MERCHANT}, **kw)


def test_memo_non_string_denied_not_crashing():
    for bad in (None, b"x", 42):
        d = evaluate(pol(), MERCHANT, "1", bad)
        assert not d.approved and "memo_invalid" in d.reasons


def test_amount_bool_underscore_and_huge_denied():
    assert evaluate(pol(), MERCHANT, True, "x").reasons == ["amount_not_a_number"]
    assert evaluate(pol(), MERCHANT, "1_0", "x").reasons == ["amount_not_a_number"]
    assert evaluate(pol(), MERCHANT, " 1.5", "x").reasons == ["amount_not_a_number"]
    assert evaluate(pol(), MERCHANT, "1e999", "x").reasons == ["amount_too_large"]


def test_bad_amount_still_reports_frozen_and_stranger():
    d = evaluate(pol(frozen=True), "G" + "A" * 55, "lots", "x")
    assert "amount_not_a_number" in d.reasons
    assert "policy_frozen" in d.reasons and "destination_invalid" in d.reasons


def test_commit_cannot_exceed_daily_cap():
    p = pol()
    with pytest.raises(ValueError):
        p.commit("999")
    assert p.spent_today_xlm == Decimal("0")


def test_bogus_network_and_allowlist_rejected_at_construction():
    with pytest.raises(ValueError):
        pol(network="bogusnet")
    with pytest.raises(ValueError):
        Policy(allowlist={"GARBAGE"})


def test_multi_asset_caps_normalized_and_commit_capped():
    p = MultiAssetPolicy(allowlist={MERCHANT},
                         caps={"xlm": AssetCaps(Decimal("5"), Decimal("20"))})
    assert evaluate_asset(p, MERCHANT, "XLM", "5", "a", commit=False).approved
    with pytest.raises(ValueError):
        p.commit("XLM", "21")
    with pytest.raises(ValueError):
        MultiAssetPolicy(allowlist={MERCHANT}, caps={})


def test_x402_non_dict_requirement_denied_not_crashing():
    p = MultiAssetPolicy(allowlist={MERCHANT},
                         caps={"XLM": AssetCaps(Decimal("5"), Decimal("20"))})
    d = evaluate_x402(p, "not-a-dict", {})
    assert not d.approved and d.reasons == ["x402_requirement_invalid"]
    d = evaluate_x402(p, {"scheme": "exact", "network": "stellar:testnet",
                          "amount": True, "asset": "native", "payTo": MERCHANT},
                      {"native": "XLM"})
    assert not d.approved and d.reasons == ["amount_not_a_number"]


def test_audit_verify_malformed_returns_false_not_crashing():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "a.jsonl")
        with open(path, "w") as fh:
            fh.write("not json\n")
        ok, count, err = verify(path)
        assert not ok and count == 1 and "invalid JSON" in err
        with pytest.raises(ValueError):
            AuditLog(path)  # refuse to fork a corrupt chain


def test_cli_invalid_caps_exit_2_not_traceback(capsys=None):
    rc = cli_main(["check", MERCHANT, "1", "--memo", "x",
                   "--max-per-tx", "lots"])
    assert rc == 2
    rc = cli_main(["check", MERCHANT, "1", "--memo", "x",
                   "--allowlist", "GARBAGE"])
    assert rc == 2
