# For judges / agents
Live demo: https://strongerma69.github.io/orbitpay-guard/ (no install)
Video: https://youtu.be/s90Um0rF-WE
Run: `pip install -r requirements.txt && PYTHONPATH=src python -m orbitpay_guard.cli demo`
Check: `PYTHONPATH=src python -m orbitpay_guard.cli check GDVSJJXDKWPMBHF2JHSIG4ZKKPE6S35RB4ERMIRMAROQRXSPTOQXPGHR 1.5 --memo "invoice 42"`
Tests: `PYTHONPATH=src python -m pytest -q` (32 Python; pip install pytest first) and `node tests/test_ui_policy.mjs` (16 browser-mirror).
No secrets needed: demo uses ephemeral Friendbot-funded testnet accounts.
Security limits: see SECURITY.md (pre-signing policy layer, not custody).
