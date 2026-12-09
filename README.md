# Coles vs Woolies specials (Northgate, Glenorchy TAS 7009)

A static page that compares our usual and sometimes buys between Coles and Woolworths Northgate,
for this week's specials and an estimate for next week.

## Setup (once)
1. **Settings → Pages**: Source "Deploy from a branch", branch `main`, folder `/ (root)`.
   The page will be at https://djgraver.github.io/groceries/
2. On the computer you'll refresh from, install **Git** and **Python 3**
   (Windows: https://git-scm.com and https://www.python.org, tick "Add Python to PATH"; Mac: run
   `xcode-select --install` in Terminal for Git, and Python from python.org).
3. Get a copy of this repo: `git clone https://github.com/djgraver/groceries` (GitHub Desktop works too).
   Git needs to know who you are and be able to push to GitHub:
   * `git config --global user.name "Your Name"` and `git config --global user.email "you@example.com"`
   * push access: clone with SSH (`git@github.com:djgraver/groceries.git`) if you have an SSH key on
     GitHub, or sign in with `gh auth login` / a personal access token when the first push asks.

## Refreshing prices
**Linux:** run `./refresh-prices.sh` in the repo folder (add `coles` or `woolworths` to fetch just one).
The first run makes a private Python environment in `.venv` (needs `python3-venv` on Debian/Ubuntu).

**Windows / Mac:** double-click **`Refresh prices (Windows).bat`** or **`Refresh prices (Mac).command`**.
It pulls the latest item list, fetches prices from both stores over your home connection (about a minute
for a short list), pushes them to GitHub and opens the page. On a Mac, the first time you may need to
right-click → Open to get past the "unidentified developer" warning.

Specials change on Wednesdays, so running it on Wednesday or later gets the new week.

## Editing the item list
Edit [`items.csv`](items.csv) (on GitHub: open it, click the pencil). Columns:

| column | meaning |
|---|---|
| `name` | what shows on the page |
| `category` | any grouping you like (Dairy, Pantry...) |
| `frequency` | `usual` or `sometimes` |
| `search` | what to search for at both stores (be specific: brand + size works best) |
| `coles_id` | optional: exact Coles product number (the digits at the end of a coles.com.au product URL) |
| `woolworths_id` | optional: exact Woolworths stockcode (the number in a woolworths.com.au product URL) |
| `notes` | anything, not shown |

Saving the file re-runs the price fetch automatically.

## How it works and its limits
* `scripts/fetch_prices.py` calls the same JSON endpoints the stores' websites use. There is no public
  API, so it can break when either site changes, and both use bot protection that may block GitHub's
  servers. If a store fails, the page keeps that store's last good prices and shows a warning.
* Both stores block GitHub's servers (tested 9 Dec 2026), which is why prices are refreshed from home.
  The "Fetch prices" GitHub workflow is kept, manual only, in case you ever add an Australian proxy URL
  as a repo secret named `SCRAPE_PROXY`.
* Prices are the stores' online prices. Tasmanian in-store prices are usually the same but not always.
* Next week: neither store publishes next week's prices through their site data, so "Next week" is an
  estimate from each item's weekly special history (`data/history.json`), clearly marked "est.".
  It needs a few weeks of history before it says anything useful.
