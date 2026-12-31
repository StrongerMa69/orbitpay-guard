from decimal import Decimal
from orbitpay_guard.policy import Policy, evaluate
DEST="GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR"
def pol(**kw): return Policy(allowlist={DEST}, **kw)
def test_approved_payment():
    d=evaluate(pol(), DEST, "1.5", "invoice 42"); assert d.approved and d.reasons==["approved"]
def test_allowlist_blocks_stranger():
    d=evaluate(pol(), "GBI4UEL6PBGICRBKHR46X262KOXP52KOBFFAXS33ASS4QKCN2YPZSTSP", "1", "x"); assert not d.approved and "destination_not_allowlisted" in d.reasons
def test_per_tx_cap():
    d=evaluate(pol(), DEST, "999", "x"); assert "exceeds_per_tx_cap" in d.reasons
def test_daily_cap_accumulates():
    p=pol(max_per_tx_xlm=Decimal("10"), max_per_day_xlm=Decimal("12"))
    assert evaluate(p, DEST, "10", "a").approved
    d=evaluate(p, DEST, "5", "b"); assert "exceeds_daily_cap" in d.reasons
def test_memo_required_and_length():
    assert "memo_required" in evaluate(pol(), DEST, "1", "").reasons
    assert "memo_too_long_max_28_bytes" in evaluate(pol(), DEST, "1", "x"*29).reasons
def test_bad_amount():
    assert evaluate(pol(), DEST, "lots", "x").reasons==["amount_not_a_number"]
    assert "amount_must_be_positive" in evaluate(pol(), DEST, "0", "x").reasons
def test_denial_does_not_spend_budget():
    p=pol(); evaluate(p, DEST, "999", "x"); assert p.spent_today_xlm==Decimal("0")
