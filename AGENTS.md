# For judges / agents
Run: `pip install -r requirements.txt && PYTHONPATH=src python -m orbitpay_guard.cli demo`
Tests: `PYTHONPATH=src python -m pytest -q` (or `python -m unittest` style via pytest).
No secrets needed: demo uses ephemeral Friendbot-funded testnet accounts.
