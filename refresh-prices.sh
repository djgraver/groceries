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

echo "Fetching prices slowly on purpose (roughly 4 minutes per store for 14 items)..."
status=0
.venv/bin/python scripts/fetch_prices.py "$@" || status=$?
if [ "$status" -eq 3 ]; then
  git checkout -q -- data 2>/dev/null || true
  echo
  echo "No new prices this time, so nothing was pushed. The page keeps showing the last good prices."
  echo "Try again in a while. If Coles keeps showing a bot check, give it an hour or so."
  exit 0
elif [ "$status" -ne 0 ]; then
  echo "The price fetcher crashed. Run with DEBUG=1 ./refresh-prices.sh for details, and send them to Claude."
  exit 1
fi

git add data
if git diff --cached --quiet; then
  echo "No price changes."
else
  git commit -qm "Update prices (home) $(date +%F)"
  if git push -q; then
    echo
    echo "Pushed. The page updates in a minute or two: https://djgraver.github.io/groceries/"
  else
    echo "Saved locally but the push failed (GitHub sign-in?). Fix that, then run: git push"
  fi
fi
