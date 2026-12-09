#!/usr/bin/env bash
# Fetch this week's Coles and Woolworths prices over your home connection and publish them.
# Linux/Mac. Needs git and python3 (with venv: on Debian/Ubuntu `sudo apt install python3-venv`).
# Usage: ./refresh-prices.sh            both stores
#        ./refresh-prices.sh coles      just one store (coles or woolworths)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

echo "Getting latest item list..."
git pull -q --rebase

# Private Python environment in .venv (avoids "externally managed environment" errors)
if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up .venv..."
  python3 -m venv .venv
fi
.venv/bin/python -c "import curl_cffi" 2>/dev/null || .venv/bin/pip install -q curl_cffi

echo "Fetching prices (about a minute)..."
.venv/bin/python scripts/fetch_prices.py "$@"

git add data
if git diff --cached --quiet; then
  echo "No price changes."
else
  git commit -qm "Update prices (home) $(date +%F)"
  git push -q
  echo "Pushed. The page updates in a minute or two."
fi
python3 - <<'PY'
import json
d = json.load(open("data/prices.json"))
for s, v in d["stores"].items():
    print(f"  {s}: {'OK, ' + str(len(v.get('items', {}))) + ' items' if v.get('ok') else 'FAILED: ' + str(v.get('error'))}")
PY
echo "https://djgraver.github.io/groceries/"
