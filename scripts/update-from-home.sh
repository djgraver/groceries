#!/usr/bin/env bash
# Fetch prices from this computer (a home internet connection is rarely blocked) and push them.
# One-off setup: git clone https://github.com/djgraver/groceries && pip install curl_cffi
# Schedule it daily with cron, e.g.:  15 6 * * *  /path/to/groceries/scripts/update-from-home.sh
set -euo pipefail
cd "$(dirname "$0")/.."
git pull -q --rebase
python3 scripts/fetch_prices.py
git add data/
git diff --cached --quiet || { git commit -qm "Update prices (home) $(date +%F)"; git push -q; }
