#!/usr/bin/env bash
# Double-click to fetch this week's Coles and Woolworths prices and publish them to the page.
# Needs Git and Python 3, and this folder cloned from GitHub (see README).
set -e
cd "$(dirname "$0")"
trap 'echo; echo "Something went wrong - see the messages above."; read -n1 -p "Press a key to close"' ERR
echo "Getting latest item list..."
git pull -q --rebase
python3 -c "import curl_cffi" 2>/dev/null || { echo "Installing curl_cffi..."; python3 -m pip install -q --user curl_cffi; }
echo "Fetching prices (about a minute)..."
python3 scripts/fetch_prices.py
git add data
git diff --cached --quiet || { git commit -qm "Update prices (home)"; git push -q; }
echo; echo "Done. The page updates in a minute or two."
open "https://djgraver.github.io/groceries/" 2>/dev/null || xdg-open "https://djgraver.github.io/groceries/" 2>/dev/null || true
