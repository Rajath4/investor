# scripts/generate_groww_token.py

# from repo root
# export GROWW_API_KEY="YOUR_API_KEY"
# export GROWW_API_SECRET="YOUR_API_SECRET"
# .venv/bin/python scripts/generate_groww_token.py
# # verify token written
# grep GROWW_ACCESS_TOKEN .env || tail -n 5 .env
import os
from pathlib import Path

# Use environment variables to avoid putting secrets in shell history
api_key = os.environ.get("GROWW_API_KEY")
api_secret = os.environ.get("GROWW_API_SECRET")
if not api_key or not api_secret:
    raise SystemExit("Set GROWW_API_KEY and GROWW_API_SECRET in your shell before running.")

try:
    from growwapi import GrowwAPI
except Exception as e:
    raise SystemExit("growwapi package not available: " + str(e))

# Some SDKs expose a classmethod; handle both classmethod or module-level helper.
if hasattr(GrowwAPI, "get_access_token"):
    token = GrowwAPI.get_access_token(api_key=api_key, secret=api_secret)
else:
    # Fallback: try constructing and using a helper if present
    token = None
    try:
        token = GrowwAPI(api_key, secret)  # not typical; keeps defensive
    except Exception:
        pass
    if token is None:
        raise SystemExit("Cannot find token exchange method in growwapi. Check SDK docs.")

# If token is returned as dict, extract string
if isinstance(token, dict):
    token = token.get("token") or token.get("access_token") or str(token)

token = str(token)
env_path = Path(".env")
lines = env_path.read_text() if env_path.exists() else ""
# Replace existing GROWW_ACCESS_TOKEN line or append
new_lines = []
found = False
for line in lines.splitlines():
    if line.startswith("GROWW_ACCESS_TOKEN="):
        new_lines.append(f"GROWW_ACCESS_TOKEN={token}")
        found = True
    else:
        new_lines.append(line)
if not found:
    new_lines.append(f"GROWW_ACCESS_TOKEN={token}")
env_path.write_text("\n".join([l for l in new_lines if l is not None]) + "\n")
print("Wrote GROWW_ACCESS_TOKEN to .env")