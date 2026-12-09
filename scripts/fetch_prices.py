#!/usr/bin/env python3
"""Fetch current Coles and Woolworths prices for the items in items.csv.

Writes:
  data/prices.json   - what the web page reads (latest prices per item, per store)
  data/history.json  - one entry per item, per store, per specials week (Wed-Tue),
                       used to estimate future specials

Both supermarkets have no public API. This uses the same JSON endpoints their
websites use, so it can break when they change their sites or block the
request (both use bot protection that often blocks cloud/datacenter IPs).
A failure for one store never wipes that store's previous data: the old
prices are kept and marked stale, and the error is shown on the page.

Run locally:  pip install curl_cffi && python scripts/fetch_prices.py
Optional env: SCRAPE_PROXY=http://user:pass@host:port  (e.g. an AU residential proxy)
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
ITEMS_CSV = ROOT / "items.csv"
CONFIG = ROOT / "config.json"
PRICES = ROOT / "data" / "prices.json"
HISTORY = ROOT / "data" / "history.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

try:  # curl_cffi mimics a real Chrome TLS fingerprint, which bot filters check
    from curl_cffi import requests as http
    IMPERSONATE = {"impersonate": "chrome"}
except ImportError:  # pragma: no cover
    import requests as http  # type: ignore
    IMPERSONATE = {}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def new_session():
    s = http.Session(**IMPERSONATE)
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-AU,en;q=0.9"})
    proxy = os.environ.get("SCRAPE_PROXY")
    if proxy:
        s.proxies = {"http": proxy, "https": proxy}
    return s


def to_float(v):
    try:
        return round(float(v), 2) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def specials_week_start(now: dt.datetime) -> dt.date:
    """Both chains run specials Wednesday to Tuesday."""
    d = now.date()
    return d - dt.timedelta(days=(d.weekday() - 2) % 7)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def norm_words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (s or "").lower()))


def pick_best(results: list[dict], term: str, pinned: str | None) -> dict | None:
    """Pinned product id wins; otherwise the result sharing most words with the
    search term (ties keep the store's own relevance order)."""
    if not results:
        return None
    if pinned:
        for r in results:
            if str(r.get("id")) == str(pinned):
                return r
    want = norm_words(term)
    best, best_score = results[0], -1.0
    for i, r in enumerate(results[:10]):
        have = norm_words(f"{r.get('brand', '')} {r.get('name', '')} {r.get('size', '')}")
        score = len(want & have) - i * 0.01
        if score > best_score:
            best, best_score = r, score
    return best


def find_keys(obj, pattern, depth=0, found=None):
    """Values of keys matching pattern anywhere in a JSON object (to check which store answered)."""
    found = [] if found is None else found
    if depth > 6 or len(found) > 20:
        return found
    if isinstance(obj, dict):
        for k, v in obj.items():
            if pattern.search(k) and isinstance(v, (str, int)):
                found.append(v)
            else:
                find_keys(v, pattern, depth + 1, found)
    elif isinstance(obj, list):
        for v in obj[:5]:
            find_keys(v, pattern, depth + 1, found)
    return found


# --------------------------------------------------------------------------- Coles

class Coles:
    BASE = "https://www.coles.com.au"

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.s = new_session()
        self.build_id = None
        self.store_id = cfg.get("storeId")
        self.store_name = cfg.get("storeName")
        self.seen_store_ids = set()

    def start(self):
        r = self.s.get(self.BASE + "/", timeout=30)
        m = re.search(r'"buildId"\s*:\s*"([^"]+)"', r.text)
        if r.status_code != 200 or not m:
            raise RuntimeError(f"Coles homepage blocked or changed (HTTP {r.status_code}, no buildId); "
                               "probably bot protection")
        self.build_id = m.group(1)
        if not self.store_id:
            self.store_id = self.find_store()
        if self.store_id:
            # Coles' site keeps the chosen store in a cookie; spelling varies, so set both (best effort).
            for name in ("fulfillmentStoreId", "fulfilmentStoreId"):
                self.s.cookies.set(name, str(self.store_id), domain=".coles.com.au")
        log(f"Coles buildId {self.build_id}, store {self.store_id or 'default'}")

    def find_store(self) -> str | None:
        """Coles store pages end in the store number, e.g. /find-stores/coles/tas/northgate-1234."""
        want = (self.cfg.get("storeName") or "Coles Northgate").lower().replace("coles", "").strip()
        state = (self.cfg.get("state") or "tas").lower()
        for url in (f"{self.BASE}/find-stores/coles/{state}", f"{self.BASE}/find-stores"):
            try:
                html = self.s.get(url, timeout=30).text
            except Exception as e:  # noqa: BLE001
                log("Coles store lookup failed:", e)
                continue
            links = set(re.findall(r'/find-stores/coles/[a-z]+/([a-z0-9-]+?)-(\d{2,5})(?=["/?#])', html))
            for words in (want, "glenorchy"):
                for slug_, num in sorted(links):
                    if words and words.split()[0] in slug_:
                        log(f"Coles store found: {slug_} = {num}")
                        self.store_name = "Coles " + slug_.replace("-", " ").title()
                        return num
            log(f"Coles store lookup: {len(links)} store links on {url}, no match for {want!r}")
        return None

    def search(self, term: str) -> list[dict]:
        url = f"{self.BASE}/_next/data/{self.build_id}/en/search/products.json"
        r = self.s.get(url, params={"q": term}, timeout=30,
                       headers={"Accept": "application/json", "x-nextjs-data": "1"})
        if r.status_code != 200:
            raise RuntimeError(f"Coles search HTTP {r.status_code}")
        data = r.json()
        self.seen_store_ids.update(str(v) for v in find_keys(data, re.compile(r"store_?id", re.I)))
        results = (data.get("pageProps", {}).get("searchResults", {}) or {}).get("results", []) or []
        out = []
        for p in results:
            if p.get("_type") != "PRODUCT" or not p.get("pricing"):
                continue
            pr = p["pricing"]
            now, was = to_float(pr.get("now")), to_float(pr.get("was"))
            unit = pr.get("comparable") or ((pr.get("unit") or {}).get("price") and
                                            f"${pr['unit']['price']} / {pr['unit'].get('ofMeasureQuantity', '')}{pr['unit'].get('ofMeasureUnits', '')}")
            promo = str(pr.get("promotionType") or pr.get("specialType") or "")
            offer = pr.get("offerDescription") or pr.get("promotionDescription") or ""
            multi = pr.get("multiBuyPromotion") or None
            # A real special has a was-price or a multi-buy deal. Down Down / Every Day
            # labels without a was-price are just the normal price, so not a special.
            discounted = bool(was and now and was > now)
            on_special = bool(discounted or multi or re.search(r"\bfor \$|\bany \d", offer, re.I))
            half = bool(discounted and now <= was * 0.51 + 0.01)
            label = None
            if re.search(r"down", promo, re.I):
                label = "Down Down"
            elif re.search(r"every", promo, re.I):
                label = "Every Day"
            name = " ".join(x for x in [p.get("brand"), p.get("name"), p.get("size")] if x)
            out.append({
                "id": str(p.get("id")),
                "brand": p.get("brand"), "name": p.get("name"), "size": p.get("size"),
                "title": name,
                "price": now, "was": was if discounted else None,
                "unitPrice": unit or None,
                "onSpecial": on_special, "halfPrice": half, "label": label,
                "offer": offer or (multi and multi.get("description")) or None,
                "available": p.get("availability", True),
                "raw": {k: pr.get(k) for k in ("promotionType", "specialType", "onlineSpecial",
                                                 "offerDescription", "promotionDescription",
                                                 "priceDescription", "saveAmount") if pr.get(k) not in (None, "", False)},
                "url": f"{self.BASE}/product/{slug(name)}-{p.get('id')}",
            })
        return out


# ------------------------------------------------------------------- Woolworths

class Woolworths:
    BASE = "https://www.woolworths.com.au"

    def __init__(self, cfg: dict, postcode: str):
        self.cfg = cfg
        self.postcode = postcode
        self.s = new_session()
        self.store_id = cfg.get("storeId")
        self.store_name = cfg.get("storeName")

    def start(self):
        r = self.s.get(self.BASE + "/", timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"Woolworths homepage HTTP {r.status_code}; site down or blocking")
        if not self.store_id:
            try:
                r = self.s.get(self.BASE + "/apis/ui/StoreLocator/Stores", timeout=30,
                               params={"Max": 3, "Division": "SUPERMARKETS", "Facility": "",
                                       "postcode": self.postcode},
                               headers={"Accept": "application/json"})
                stores = r.json().get("Stores") or []
                pick = next((x for x in stores if "northgate" in (x.get("Name", "") + x.get("AddressLine1", "")).lower()),
                            stores[0] if stores else None)
                if pick:
                    self.store_id = str(pick.get("StoreNo"))
                    self.store_name = f"Woolworths {pick.get('Name')}"
            except Exception as e:  # noqa: BLE001
                log("Woolworths store lookup failed:", e)
        log(f"Woolworths store {self.store_id or 'default'} {self.store_name}")

    def _convert(self, p: dict) -> dict:
        now, was = to_float(p.get("Price")), to_float(p.get("WasPrice"))
        centre = (p.get("CentreTag") or {}).get("TagContentText") or ""
        name = p.get("DisplayName") or p.get("Name") or ""
        return {
            "id": str(p.get("Stockcode")),
            "brand": p.get("Brand"), "name": name, "size": p.get("PackageSize"),
            "title": name,
            "price": now if now is not None else to_float(p.get("InstorePrice")),
            "was": was if was and now and was > now else None,
            "unitPrice": p.get("CupString") or None,
            "onSpecial": bool(p.get("IsOnSpecial") or (was and now and was > now)),
            "halfPrice": bool(p.get("IsHalfPrice")),
            "offer": re.sub(r"<[^>]+>", " ", centre).strip() or None,
            "available": p.get("IsAvailable", True) and p.get("IsInStock", True),
            "url": f"{self.BASE}/shop/productdetails/{p.get('Stockcode')}",
        }

    def search(self, term: str) -> list[dict]:
        body = {"SearchTerm": term, "PageSize": 24, "PageNumber": 1, "SortType": "TraderRelevance",
                "IsSpecial": False, "Filters": [], "Location": f"/shop/search/products?searchTerm={term}"}
        r = self.s.post(self.BASE + "/apis/ui/Search/products", json=body, timeout=30,
                        headers={"Accept": "application/json", "Content-Type": "application/json",
                                 "Origin": self.BASE, "Referer": self.BASE + "/"})
        if r.status_code != 200:
            raise RuntimeError(f"Woolworths search HTTP {r.status_code}")
        out = []
        for group in r.json().get("Products") or []:
            for p in group.get("Products") or ([group] if group.get("Stockcode") else []):
                if p.get("Stockcode"):
                    out.append(self._convert(p))
        return out

    def product(self, stockcode: str) -> dict | None:
        r = self.s.get(f"{self.BASE}/apis/ui/product/detail/{stockcode}", timeout=30,
                       headers={"Accept": "application/json"})
        if r.status_code != 200:
            return None
        p = r.json().get("Product")
        return self._convert(p) if p else None


# ------------------------------------------------------------------------- main

def load_items() -> list[dict]:
    with ITEMS_CSV.open(newline="", encoding="utf-8-sig") as f:
        rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]
    items = []
    for r in rows:
        if not r.get("name") or r["name"].startswith("#"):
            continue
        items.append({
            "key": slug(r["name"]),
            "name": r["name"],
            "category": r.get("category") or "Other",
            "frequency": (r.get("frequency") or "usual").lower(),
            "search": r.get("search") or r["name"],
            "colesId": r.get("coles_id") or None,
            "woolworthsId": r.get("woolworths_id") or None,
            "notes": r.get("notes") or "",
        })
    return items


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return default


def run_store(name: str, client, items: list[dict], previous: dict) -> dict:
    """Returns {"ok", "error", "storeId", "storeName", "fetchedAt", "items": {key: product}}."""
    result = {"ok": False, "error": None, "items": {}, "fetchedAt": None,
              "storeId": None, "storeName": client.cfg.get("storeName")}
    try:
        client.start()
        result["storeId"] = client.store_id
        result["storeName"] = getattr(client, "store_name", None) or result["storeName"]
        failures = 0
        for it in items:
            pinned = it["colesId"] if name == "coles" else it["woolworthsId"]
            try:
                prod = None
                if name == "woolworths" and pinned:
                    prod = client.product(pinned)
                if not prod:
                    prod = pick_best(client.search(it["search"]), it["search"], pinned)
                if prod:
                    prod["matchedBy"] = "pinned id" if pinned and prod["id"] == str(pinned) else "search"
                    result["items"][it["key"]] = prod
            except Exception as e:  # noqa: BLE001
                failures += 1
                log(f"{name}: {it['name']}: {e}")
                if failures >= 3 and not result["items"]:
                    raise RuntimeError(f"{name} searches failing: {e}") from e
            time.sleep(1.0)  # be polite
        if getattr(client, "seen_store_ids", None):
            result["storeIdsInResponses"] = sorted(client.seen_store_ids)[:10]
            log(f"{name}: store ids seen in responses: {result['storeIdsInResponses']}")
        result["storeName"] = getattr(client, "store_name", None) or result["storeName"]
        result["ok"] = bool(result["items"]) or not items
        result["fetchedAt"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        if not result["ok"]:
            result["error"] = "No products returned"
    except Exception as e:  # noqa: BLE001
        log(traceback.format_exc())
        result["error"] = str(e)[:300]
    if not result["ok"] and previous:
        # keep last good data, flagged as stale
        kept = dict(previous)
        kept.update({"ok": False, "stale": True, "error": result["error"],
                     "lastAttempt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
        return kept
    return result


def update_history(history: dict, week: str, stores: dict) -> dict:
    for store, res in stores.items():
        if res.get("stale"):
            continue
        for key, p in res.get("items", {}).items():
            weeks = history.setdefault(key, {}).setdefault(store, {})
            weeks[week] = {"price": p.get("price"), "was": p.get("was"),
                           "special": p.get("onSpecial"), "half": p.get("halfPrice")}
            # keep about a year
            for old in sorted(weeks)[:-60]:
                del weeks[old]
    return history


def main(argv: list[str]) -> int:
    only = set(a.lower() for a in argv[1:])  # e.g. "coles" to fetch just one store
    cfg = read_json(CONFIG, {})
    items = load_items()
    prev = read_json(PRICES, {})
    prev_stores = prev.get("stores", {})
    tz = ZoneInfo(cfg.get("timezone", "Australia/Hobart"))
    now = dt.datetime.now(tz)
    week = specials_week_start(now).isoformat()

    stores = {}
    for name in ("coles", "woolworths"):
        if only and name not in only:
            stores[name] = prev_stores.get(name, {"ok": False, "error": "Not fetched yet", "items": {}})
            continue
        client = Coles(cfg.get("coles", {})) if name == "coles" else \
            Woolworths(cfg.get("woolworths", {}), cfg.get("postcode", "7009"))
        stores[name] = run_store(name, client, items, prev_stores.get(name))
        log(f"{name}: ok={stores[name].get('ok')} items={len(stores[name].get('items', {}))} "
            f"error={stores[name].get('error')}")

    history = update_history(read_json(HISTORY, {}), week, stores)
    out = {
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "weekStart": week,
        "weekEnd": (dt.date.fromisoformat(week) + dt.timedelta(days=6)).isoformat(),
        "postcode": cfg.get("postcode"),
        "items": items,
        "stores": stores,
    }
    PRICES.parent.mkdir(exist_ok=True)
    PRICES.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    HISTORY.write_text(json.dumps(history, indent=1, sort_keys=True) + "\n")
    # Exit 0 even if a store failed: the page shows the error and keeps old data.
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
