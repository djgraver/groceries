# Coles vs Woolies specials (Northgate, Glenorchy TAS 7009)

A static page that compares our usual and sometimes buys between Coles and Woolworths Northgate,
for this week's specials and an estimate for next week.

## Setup (once)
1. **Settings → Pages**: Source "Deploy from a branch", branch `main`, folder `/ (root)`.
   The page will be at https://djgraver.github.io/groceries/
2. **Actions tab**: if prompted, enable workflows. Then open "Fetch prices" and press **Run workflow**
   to get the first prices (it also runs every morning around 6am Hobart time).
3. **Settings → Actions → General → Workflow permissions**: make sure "Read and write permissions" is
   allowed, so the workflow can commit the price data.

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
* **First test run (9 Dec 2026): both stores blocked GitHub's servers** (Coles served its bot check page,
  Woolworths returned 503, possibly its current outage). Two ways round it:
  * Run it from home, where a normal Australian internet connection usually gets through:
    `scripts/update-from-home.sh` (Mac/Linux, schedule with cron) or `scripts/update-from-home.ps1`
    (Windows, schedule with Task Scheduler). It fetches and pushes the data; the page updates itself.
  * Or add an Australian residential proxy URL (paid service) as a repo secret named `SCRAPE_PROXY`,
    and the daily GitHub run will use it.
* Prices are the stores' online prices. Tasmanian in-store prices are usually the same but not always.
* Next week: neither store publishes next week's prices through their site data, so "Next week" is an
  estimate from each item's weekly special history (`data/history.json`), clearly marked "est.".
  It needs a few weeks of history before it says anything useful.
