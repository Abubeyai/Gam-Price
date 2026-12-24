#!/usr/bin/env python3
"""
DalasiWatch GM — Zero-dependency live data sync script.
Designed to run daily via GitHub Actions on free hosting.

Fetches (with graceful fallback to data/baseline.json):
1. CBG official daily valuation FX rates (fallback: open.er-api.com)
2. Open-Meteo live solar radiation & temperature for 5 Gambian towns
3. HDX CKAN API metadata for WFP Gambia Food Prices CSV (if reachable)
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE_PATH = ROOT / "data" / "baseline.json"
OUTPUT_PATH = ROOT / "data" / "latest.json"
UA = {"User-Agent": "DalasiWatchGM/1.0 (+https://github.com)"}


def fetch_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_json(url: str, timeout: int = 12) -> dict:
    return json.loads(fetch_text(url, timeout=timeout))


def update_fx(data: dict) -> str:
    """Try CBG HTML table first, then fallback to open.er-api.com."""
    # 1. Try Central Bank of The Gambia official valuation table
    try:
        html = fetch_text("https://www.cbg.gm/indicative-exchange-rates-latest", timeout=10)
        targets = {
            "United States Dollar": "USD",
            "Euro": "EUR",
            "Great British Pound": "GBP",
            "Swiss Franc": "CHF",
        }
        found = {}
        for label, code in targets.items():
            m = re.search(
                rf"{re.escape(label)}.*?>\s*(\d+(?:\.\d+)?)\s*<",
                html,
                re.IGNORECASE | re.DOTALL,
            )
            if m:
                val = float(m.group(1))
                if 10 < val < 500:  # sanity bounds for GMD
                    found[code] = round(val, 2)
        if len(found) >= 3:
            data["fx_official"]["rates"].update(found)
            data["fx_official"]["as_of"] = dt.date.today().isoformat()
            data["fx_official"]["source"] = "CBG Daily Valuation (live sync)"
            return f"cbg:{len(found)}"
    except Exception as exc:
        print(f"[fx] CBG fetch skipped: {exc}")

    # 2. Fallback: open.er-api.com (free, no key)
    try:
        payload = fetch_json("https://open.er-api.com/v6/latest/USD", timeout=10)
        rates = payload.get("rates", {})
        gmd_per_usd = float(rates.get("GMD", 0))
        if 20 < gmd_per_usd < 300:
            data["fx_official"]["rates"] = {
                "USD": round(gmd_per_usd, 2),
                "EUR": round(gmd_per_usd / float(rates["EUR"]), 2),
                "GBP": round(gmd_per_usd / float(rates["GBP"]), 2),
                "CHF": round(gmd_per_usd / float(rates["CHF"]), 2),
            }
            data["fx_official"]["as_of"] = dt.date.today().isoformat()
            data["fx_official"]["source"] = "open.er-api.com (mid-market sync)"
            return "er-api:4"
    except Exception as exc:
        print(f"[fx] open.er-api fallback skipped: {exc}")

    return "baseline"


def update_solar(data: dict) -> str:
    """Fetch live shortwave radiation & max temp for Gambian towns via Open-Meteo."""
    towns = data["solar"]["towns"]
    updated = 0
    for name, info in towns.items():
        lat, lon = info["lat"], info["lon"]
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            "&daily=temperature_2m_max,shortwave_radiation_sum"
            "&past_days=7&forecast_days=1&timezone=Africa%2FBanjul"
        )
        try:
            payload = fetch_json(url, timeout=10)
            daily = payload.get("daily", {})
            rad_list = [x for x in daily.get("shortwave_radiation_sum", []) if x is not None]
            temp_list = [x for x in daily.get("temperature_2m_max", []) if x is not None]
            if rad_list:
                # Open-Meteo returns MJ/m^2/day; divide by 3.6 -> kWh/m^2/day (peak sun hours)
                avg_psh = (sum(rad_list) / len(rad_list)) / 3.6
                info["peak_sun_hours"] = round(avg_psh, 2)
            if temp_list:
                info["temp_c"] = round(temp_list[-1], 1)
            updated += 1
        except Exception as exc:
            print(f"[solar] {name} skipped: {exc}")

    if updated:
        data["solar"]["as_of"] = dt.date.today().isoformat()
        data["solar"]["source"] = "Open-Meteo 7-day solar avg (live sync)"
        return f"open-meteo:{updated}/{len(towns)}"
    return "baseline"


def update_wfp_metadata(data: dict) -> str:
    """Check HDX CKAN API for latest WFP Gambia Food Prices CSV link."""
    url = "https://data.humdata.org/api/3/action/package_show?id=wfp-food-prices-for-gambia"
    try:
        payload = fetch_json(url, timeout=10)
        resources = payload.get("result", {}).get("resources", [])
        csv_res = next(
            (r for r in resources if r.get("format", "").upper() == "CSV" and "food-prices" in r.get("name", "").lower()),
            None,
        ) or next((r for r in resources if r.get("format", "").upper() == "CSV"), None)
        if csv_res:
            data["metadata"]["wfp_latest_csv_url"] = csv_res.get("url")
            data["metadata"]["wfp_last_modified"] = csv_res.get("last_modified") or csv_res.get("created")
            return "hdx:ok"
    except Exception as exc:
        print(f"[wfp] HDX metadata skipped: {exc}")
    return "baseline"


def main() -> None:
    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    data = copy.deepcopy(baseline)

    status = {
        "fx": update_fx(data),
        "solar": update_solar(data),
        "wfp": update_wfp_metadata(data),
    }

    data["metadata"]["last_updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data["metadata"]["sync_status"] = status

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH} | status={status}")


if __name__ == "__main__":
    main()
