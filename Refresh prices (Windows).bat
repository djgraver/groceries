@echo off
rem Double-click to fetch this week's Coles and Woolworths prices and publish them to the page.
rem Needs Git and Python installed, and this folder cloned from GitHub (see README).
cd /d "%~dp0"
echo Getting latest item list...
git pull -q --rebase || goto :fail
python -c "import curl_cffi" 2>nul || (echo Installing curl_cffi... & python -m pip install -q curl_cffi) || goto :fail
echo Fetching prices (about a minute)...
python scripts\fetch_prices.py || goto :fail
git add data
git diff --cached --quiet || (git commit -qm "Update prices (home)" && git push -q) || goto :fail
echo.
echo Done. The page updates in a minute or two.
start "" "https://djgraver.github.io/groceries/"
timeout /t 8 >nul
exit /b 0
:fail
echo.
echo Something went wrong - see the messages above.
pause
exit /b 1
