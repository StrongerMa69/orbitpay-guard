"""Fail-closed hardening + x402 adapter tests (v3 judge-audit fixes)."""
from decimal import Decimal

import pytest

from orbitpay_guard.policy import (
    AssetCaps, MultiAssetPolicy, Policy, evaluate, evaluate_asset,
    is_valid_stellar_account,
)
from orbitpay_guard.x402_guard import evaluate_x402

MERCHANT = "GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR"
STRANGER = "GBI4UEL6PBGICRBKHR46X262KOXP52KOBFFAXS33ASS4QKCN2YPZSTSP"


def pol(**kw):
    return Policy(allowlist={MERCHANT}, **kw)


def test_strkey_checksum_validation():
    assert is_valid_stellar_account(MERCHANT)
    assert not is_valid_stellar_account("G" + "A" * 55)      # bad checksum
    assert not is_valid_stellar_account(MERCHANT[:-1] + "A")  # tampered
    assert not is_valid_stellar_account("not-an-address")
    d = evaluate(pol(), "G" + "A" * 55, "1", "x")
    assert "destination_invalid" in d.reasons


def test_non_finite_amounts_denied_not_crashing():
    for bad in ("NaN", "Infinity", "-Infinity"):
        d = evaluate(pol(), MERCHANT, bad, "x")
        assert not d.approved and d.reasons == ["amount_not_finite"]


def test_sub_stroop_precision_denied():
    d = evaluate(pol(), MERCHANT, "0.00000001", "x")
    assert "amount_too_precise_max_7_decimals" in d.reasons
    assert evaluate(pol(), MERCHANT, "0.0000001", "x").approved  # 1 stroop ok


def test_frozen_policy_denies_everything():
    d = evaluate(pol(frozen=True), MERCHANT, "1.5", "orbitpay demo")
    assert not d.approved and "policy_frozen" in d.reasons


def test_two_phase_commit_budget_only_after_success():
    p = pol()
    d = evaluate(p, MERCHANT, "1.5", "orbitpay demo", commit=False)
    assert d.approved and p.spent_today_xlm == Decimal("0")  # tx not yet confirmed
    p.commit("1.5")                                          # Horizon said success
    assert p.spent_today_xlm == Decimal("1.5")


def test_invalid_caps_rejected():
    with pytest.raises(ValueError):
        Policy(allowlist={MERCHANT}, max_per_tx_xlm=Decimal("30"),
               max_per_day_xlm=Decimal("20"))
    with pytest.raises(ValueError):
        AssetCaps(Decimal("0"), Decimal("20"))


def mpol(**kw):
    return MultiAssetPolicy(
        allowlist={MERCHANT},
        caps={"XLM": AssetCaps(Decimal("5"), Decimal("20")),
              "USDC": AssetCaps(Decimal("10"), Decimal("25"))}, **kw)


def test_multi_asset_freeze_and_commit():
    p = mpol(frozen=True)
    assert "policy_frozen" in evaluate_asset(p, MERCHANT, "USDC", "1", "x").reasons
    p.frozen = False
    assert evaluate_asset(p, MERCHANT, "USDC", "9.5", "api", commit=False).approved
    assert p.caps["USDC"].spent_today == Decimal("0")
    p.commit("USDC", "9.5")
    assert p.caps["USDC"].spent_today == Decimal("9.5")


USDC_CONTRACT = "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA"


def req(**over):
    base = {"scheme": "exact", "network": "stellar:testnet",
            "amount": "15000000", "asset": USDC_CONTRACT, "payTo": MERCHANT,
            "maxTimeoutSeconds": 60, "extra": {"areFeesSponsored": True}}
    base.update(over)
    return base


def test_x402_approved_within_caps_no_commit_by_default():
    p = mpol()
    d = evaluate_x402(p, req(), {USDC_CONTRACT: "USDC"})
    assert d.approved and p.caps["USDC"].spent_today == Decimal("0")


def test_x402_over_cap_and_stranger_denied():
    p = mpol()
    assert "exceeds_per_tx_cap" in evaluate_x402(
        p, req(amount="9990000000"), {USDC_CONTRACT: "USDC"}).reasons
    assert "destination_not_allowlisted" in evaluate_x402(
        p, req(payTo=STRANGER), {USDC_CONTRACT: "USDC"}).reasons


def test_x402_unknown_asset_and_network_mismatch_fail_closed():
    p = mpol()
    assert evaluate_x402(p, req(), {}).reasons == ["asset_not_allowed"]
    assert evaluate_x402(p, req(network="stellar:pubnet"),
                         {USDC_CONTRACT: "USDC"}).reasons == ["x402_network_mismatch"]
    assert evaluate_x402(p, req(scheme="upto"),
                         {USDC_CONTRACT: "USDC"}).reasons == ["x402_scheme_not_supported"]
