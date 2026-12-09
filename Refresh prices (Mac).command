#!/usr/bin/env bash
# Double-click wrapper for refresh-prices.sh
"$(dirname "$0")/refresh-prices.sh" || true
open "https://djgraver.github.io/groceries/" 2>/dev/null || true
read -n1 -p "Press a key to close"
