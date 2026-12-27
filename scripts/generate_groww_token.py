"""Generate and securely store a Groww daily access token.

Usage:
  export GROWW_API_KEY="YOUR_API_KEY"
  export GROWW_API_SECRET="YOUR_API_SECRET"
  .venv/bin/python scripts/generate_groww_token.py
"""

import os
from pathlib import Path
from maximum_delta.broker import next_groww_expiry_iso, set_groww_token

api_key = os.environ.get("GROWW_API_KEY")
api_secret = os.environ.get("GROWW_API_SECRET")
if not api_key or not api_secret:
    raise SystemExit("Set GROWW_API_KEY and GROWW_API_SECRET in your shell before running.")

try:
    from growwapi import GrowwAPI
except Exception as exc:
    raise SystemExit("growwapi package not available: " + str(exc))

if hasattr(GrowwAPI, "get_access_token"):
    token = GrowwAPI.get_access_token(api_key=api_key, secret=api_secret)
else:
    raise SystemExit("Cannot find GrowwAPI.get_access_token in installed growwapi SDK.")

if isinstance(token, dict):
    extracted = token.get("token") or token.get("access_token")
    if not extracted:
        raise SystemExit("Groww returned an unrecognized token payload (keys only: " + ", ".join(token.keys()) + ")")
    token = extracted

expires_at = next_groww_expiry_iso()
status = set_groww_token(str(token), expires_at=expires_at, persist=True)
env_path = Path(".env")
if env_path.exists():
    try:
        os.chmod(env_path, 0o600)
    except OSError:
        pass
print(f"Stored GROWW_ACCESS_TOKEN securely (mode={status['storage']}, expires_at={status['expires_at']})")
