# DalasiWatch GM

**The Gambia's live, zero-backend Cost-of-Living, Cashpower, Fuel/Fare, PURA Data Cap & Diaspora FX Reality Check.**

Built to run **100% free** on static hosting (**GitHub Pages**, **Cloudflare Pages**, or **Vercel**) with **zero database** and **automated daily data sync** via GitHub Actions.

## How Live Updates Work (Free Forever)
1. Every day at `06:00 GMT`, `.github/workflows/update-data.yml` runs `scripts/fetch_live_data.py` (Python standard library only, zero `pip` installs).
2. The script fetches:
   - **CBG official valuation FX rates** (`USD`, `EUR`, `GBP`, `CHF` → `GMD`), with fallback to `open.er-api.com`.
   - **Open-Meteo live 7-day solar irradiance & temperature** for Banjul, Serrekunda, Brikama, Farafenni, and Basse.
   - **HDX WFP Gambia Food Prices** latest CSV metadata.
3. It writes `data/latest.json` (tiny static JSON file, fast even on 3G).
4. `index.html` loads `./data/latest.json` automatically on page load and gracefully falls back to its built-in snapshot if opened offline.

## Updating Official Prices Manually (5 Seconds)
When a ministry or PURA announces a new fuel price, Cashpower tariff, CPI, or data cap, edit `data/baseline.json` and commit — the next sync (or manual workflow run) publishes it everywhere automatically.

## Free Deployment (GitHub Pages)
1. Push this folder to a public GitHub repository.
2. Go to **Settings → Pages → Build and deployment → Deploy from a branch (`main` / root)**.
3. Go to **Actions → Update Gambia Live Data → Run workflow** once to populate the latest live sync.
4. Done — your site is live on `https://<you>.github.io/dalasiwatch-gm/` for **$0/month**.
