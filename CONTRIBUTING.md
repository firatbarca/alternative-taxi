# Contributing to Alternative-Taxi

Contributions are welcome—especially new **Global Market Packs** (`markets/<iso2>/<city>.yaml`), regulated municipal tariff updates, public transit benchmarks, localization, and security/test improvements.

## Contributor License Agreement (CLA)

All contributors must agree to [CLA.md](CLA.md) before a Pull Request can be merged. This keeps the codebase cleanly licensable under both **AGPL-3.0-or-later** and **Commercial Licensing**.

## Security & Legal Rules (Non-Negotiable)

1. **Zero Unauthorized Scraping:** Do not submit scrapers targeting Uber, Bolt, FreeNow, Grab, or other ride-hailing platforms. All supply must come from APIs you are authorized to use, official municipal open data, declarative Market Packs, or allowlisted deep links.
2. **Never Commit Secrets:** Never commit `.env`, API keys, tokens, or real user data.
3. **SSRF & URL Allowlists:** Any new outbound HTTP integration must go through `backend/security/http.py` (`ALLOWED_HOSTS` + `safe_get`/`safe_post`). Any new deep-link host must be registered in `shared/deeplink.py`.
4. **Zero `innerHTML`:** Frontend code must build DOM nodes safely via `document.createElement` and `textContent`.

## Adding a New City Market Pack (No Python Code Required)

1. Copy an existing pack (e.g., `markets/pl/warsaw.yaml` or `markets/de/berlin.yaml`) to `markets/<iso2>/<city_slug>.yaml`.
2. Cite the official municipal tariff authority, with a link where possible, in `source_citation`. Add `last_verified` (YYYY-MM-DD) only if you checked the figures against that source on that date.
3. Run the validation suite locally:

```bash
pytest
mypy backend/ shared/ --strict
bandit -r backend/ shared/ -ll -ii --exclude backend/db/migrations
ruff check backend/ shared/ tests/
pip-audit -r requirements.txt
```
