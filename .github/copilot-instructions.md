# Copilot / Coding Agent Instructions — Alternative Taxi Global

- **Architecture:** Python 3.11–3.12 FastAPI backend (`backend/`), shared Pydantic v2 domain models (`shared/`), declarative YAML city Market Packs (`markets/`), and zero-`innerHTML` strict-CSP web/PWA frontend (`frontend/`).
- **Security invariants (mandatory):**
  - Never commit `.env` or real secrets; load settings only via `backend/config.py`.
  - Route every outbound HTTP request through `backend/security/http.py` (`safe_get`/`safe_post`) with explicit `ALLOWED_HOSTS` and SSRF private-IP checks.
  - Validate every deep link via `shared/deeplink.py` (`validate_deep_link`).
  - Never add unauthorized scraping adapters.
  - Never use `innerHTML` with dynamic data in `frontend/`.
- **Verification before commit:** Run `pytest`, `mypy backend/ shared/ --strict`, `bandit -r backend/ shared/ -ll -ii --exclude backend/db/migrations`, `ruff check backend/ shared/ tests/`, and `pip-audit -r requirements.txt`.
