# Alternative-Taxi (Poland Pilot)

**Compare estimated ride-hailing, licensed taxi, and public transit fares for a trip, then continue in the provider's own app or website.** Built security-first with Python 3.11+ / FastAPI, starting with **Poland as the pilot** and extending to other cities through YAML **Market Packs** and an authenticated Admin Control Plane.

> **Status: pilot.** Fares are estimates. The bundled tariff, transit, and airport figures have not been independently verified, so check the official tariff before relying on them. Booking inside the app is not implemented.

## Key Capabilities

- **Poland Pilot First:** Ships with Market Packs for **Warsaw, Kraków, Wrocław, Gdańsk/Tricity, and Poznań**, plus **London, Berlin, Paris, Rome, New York, Dubai, Tokyo, and Istanbul** — 13 cities across 9 countries.
- **Full-Bleed Interactive Map UX & Admin Control Plane:** Self-hosted Leaflet map with OpenStreetMap tiles, click-to-pin pickup/dropoff, live OSRM routes, City Zone I & Airport geofences, and a token-authenticated `/admin` dashboard to add, edit, block, or remove cities, providers, and live settings.
- **Fair-Fare Shield + Public Transit Benchmarks:** Estimates the regulated maximum taxi fare (including day/night/holiday/out-of-city zone rules and airport flat rates where configured) alongside airport/urban public transit benchmarks.
- **Dual-Currency Display:** Displays fares in local currency alongside the user's preferred home currency (e.g., `PLN` + `EUR`/`USD`/`GBP`) using cached ECB/Frankfurter rates.
- **No Unauthorized Scraping:** Combines Market Packs, an optional **Mozio v2** adapter (the only live API integration today; off unless you supply your own API key), and allowlisted universal/deep links.
- **Dual-Mode & Offline Ready:** Run locally on `127.0.0.1` with SQLite + OS Keyring (including `OFFLINE_MODE=true` for airport landings without roaming) or deploy in `cloud` mode with PostgreSQL/PostGIS and KMS.

---

## 1. Prerequisites

- **Python 3.11 or 3.12** (recommended: 3.12)
- **Required for startup:** `WATCH_PAIRING_TOKEN` (min 32 chars) and `NOMINATIM_CONTACT_EMAIL`
- **Optional (enables live Mozio quotes):** `MOZIO_API_KEY` ([Mozio website](https://www.mozio.com/))
- **Optional (enables the `/admin` dashboard):** `ADMIN_API_TOKEN` (min 32 chars)

## 2. Environment Setup

```bash
cp .env.example .env
# Generate a strong token (run once per token you need):
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
# Edit .env and set WATCH_PAIRING_TOKEN and NOMINATIM_CONTACT_EMAIL
# Optional: uncomment ADMIN_API_TOKEN and set it to a different token to enable /admin
```

Install dependencies and run database migrations:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head
```

## 3. Running Locally (Desktop / Dev)

```bash
uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8000
```

> Binding to `0.0.0.0` is blocked in `local` mode by startup security policy.

Open interactive API docs at `http://127.0.0.1:8000/docs`.

## 4. Client & Mobile Build Targets (Phase 4–5)

- **Cross-Platform Client (Planned — Phase 4):** Flutter client (iOS, Android, macOS, Windows, Linux, Web) consuming `/v1/*` APIs and signed offline Market Packs.
- **Wear OS Companion (Planned — Phase 5):** Kotlin Wear OS app authenticating to `/v1/watch/summary` using `X-Watch-Token` stored in Android Keystore over local TLS bridge.

## 5. Security Configuration

| Variable | Purpose |
| :--- | :--- |
| `APP_MODE` | `local` enforces `127.0.0.1` binding and OS-keyring encryption; `cloud` enables container host binding and requires explicit `ENCRYPTION_KEY` / KMS injection. Saved preferences are disabled in `cloud` mode because there are no user accounts yet. |
| `CORS_ORIGINS` | Explicit origin allowlist. Wildcard `*` is rejected at startup. |
| `WATCH_PAIRING_TOKEN` | Minimum 32-character secret checked with `hmac.compare_digest` on all `/v1/watch/*` routes. |
| `ADMIN_API_TOKEN` | Optional. Minimum 32-character secret for `/admin` and `/v1/admin/*`. The admin API is disabled when it is unset, including in Docker Compose. |
| `OFFLINE_MODE` | When `true`, blocks all outbound HTTP requests and serves pure local Market Pack + Haversine calculations. |
| `LOG_LEVEL` | Controls log verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`). Outbound request URLs and access-log query strings are not logged, because they can contain addresses and coordinates. |

## 6. Adding a New City or Provider (Zero-Code Market Packs)

To add a new city anywhere in the world:

1. Create `markets/<iso2_country>/<city_slug>.yaml` following the schema in `backend/markets/schema.py` (see `markets/pl/warsaw.yaml` or `markets/gb/london.yaml`).
2. If adding a new outbound HTTP provider adapter:
   - Subclass `SupplyProvider` in `backend/providers/base.py`.
   - Register its exact hostname in `ALLOWED_HOSTS` inside `backend/security/http.py`.
   - Register any deep-link host/scheme in `shared/deeplink.py`.
3. Run `pytest tests/test_market_packs.py tests/test_security.py` to validate schema, geofences, and deep-link safety.

## 7. Known Limitations per Integration Tier

- **Tier 1 (Mozio):** Optional live quotes; requires your own API key from Mozio. Offers link to the Mozio website, not to a specific booking.
- **Tier 2 (Direct Regional Fleets, planned):** Not implemented; would require agreements with fleet operators. No such agreements exist today.
- **Tier 3 (Market Pack Tariff Engine):** Works offline. Ride-hailing prices and regulated taxi maximums are both estimates from unverified Market Pack figures.
- **Tier 4 (Deep-Link Handoff):** Uber and Lyft support coordinate prefill; closed apps (Bolt, FreeNow, Grab, Careem) open via allowlisted universal links.

## 8. Running Security & Quality Gates

```bash
pytest
mypy backend/ shared/ --strict
bandit -r backend/ shared/ -ll -ii --exclude backend/db/migrations
ruff check backend/ shared/ tests/
pip-audit -r requirements.txt
```

## 9. Reporting a Security Vulnerability

See [SECURITY.md](SECURITY.md) for the full threat model and responsible disclosure instructions.

## 10. Contributing & Licensing

- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) and [CLA.md](CLA.md). All PR contributors must accept the CLA and pass CI (`pytest`, `mypy --strict`, `bandit`, `ruff`, `pip-audit`, TruffleHog).
- **Dual License:** **AGPL-3.0-or-later** ([LICENSE](LICENSE)), which permits commercial use under its terms, or a separate Commercial License for use without those obligations. See [LICENSING.md](LICENSING.md) and [COMMERCIAL_LICENSE.md](COMMERCIAL_LICENSE.md). Trademarks and brand assets are reserved.

## 11. Trademarks and Non-Affiliation

Alternative-Taxi is an independent project with no commercial partners. It is not affiliated with, endorsed by, sponsored by, or officially connected to any ride-hailing, taxi, transit, mapping, booking, or payment company, or any public authority, named or linked in this repository or the application, including Uber, Bolt, FreeNow, Lyft, and Mozio.

All product names, company names, logos, and trademarks belong to their respective owners. They are used only to identify the services being compared or linked to. Fares and availability shown here are estimates and are not offers or quotes from those companies unless the application explicitly says so.
