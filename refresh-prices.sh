#!/usr/bin/env bash
# Fetch this week's Coles and Woolworths prices over your home connection and publish them.
# Linux/Mac. Needs git and python3 (with venv: on Debian/Ubuntu `sudo apt install python3-venv`).
# Usage: ./refresh-prices.sh            both stores
#        ./refresh-prices.sh coles      just one store (coles or woolworths)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if ! git config user.email >/dev/null || ! git config user.name >/dev/null; then
  echo "Git doesn't know who you are yet. Run these once, then try again:"
  echo '  git config --global user.name "Your Name"'
  echo '  git config --global user.email "you@example.com"'
  exit 1
fi

echo "Getting latest item list..."
# --autostash copes with price data left over from a run that couldn't commit
git pull -q --rebase --autostash

# Private Python environment in .venv (avoids "externally managed environment" errors)
if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up .venv..."
  PIP_DISABLE_PIP_VERSION_CHECK=1 python3 -m venv .venv
fi
.venv/bin/python -c "import curl_cffi" 2>/dev/null || PIP_DISABLE_PIP_VERSION_CHECK=1 .venv/bin/pip install -q curl_cffi

echo "Fetching prices (about a minute)..."
.venv/bin/python scripts/fetch_prices.py "$@"

git add data
if git diff --cached --quiet; then
  echo "No price changes."
else
  git commit -qm "Update prices (home) $(date +%F)"
  if git push -q; then
    echo "Pushed. The page updates in a minute or two."
  else
    echo "Saved locally but the push failed (GitHub sign-in?). Fix that, then run: git push"
  fi
fi
python3 - <<'PY'
import json
d = json.load(open("data/prices.json"))
for s, v in d["stores"].items():
    print(f"  {s}: {'OK, ' + str(len(v.get('items', {}))) + ' items' if v.get('ok') else 'FAILED: ' + str(v.get('error'))}")
PY
echo "https://djgraver.github.io/groceries/"
