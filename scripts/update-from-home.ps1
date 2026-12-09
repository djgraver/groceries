# Windows version. One-off setup: install Git + Python, then
#   git clone https://github.com/djgraver/groceries ; pip install curl_cffi
# Schedule daily in Task Scheduler: powershell -ExecutionPolicy Bypass -File C:\path\to\groceries\scripts\update-from-home.ps1
Set-Location (Join-Path $PSScriptRoot "..")
git pull -q --rebase
python scripts/fetch_prices.py
git add data/
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { git commit -qm "Update prices (home) $(Get-Date -Format yyyy-MM-dd)"; git push -q }
