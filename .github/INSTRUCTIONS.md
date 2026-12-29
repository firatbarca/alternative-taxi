# Agent / Automation Notes

- **Project root**: the directory containing `backend/`, `shared/`, `markets/`, `requirements.txt`, `pyproject.toml`, and `alembic.ini`.
- **Python**: use 3.11–3.12 per `pyproject.toml`; install `requirements-dev.txt` for tests and security CI tools.
- **Before first API run**: copy `.env.example` → `.env`, set `WATCH_PAIRING_TOKEN` (min 32 chars) and `NOMINATIM_CONTACT_EMAIL`, then run `alembic upgrade head`.
- **Run local server**: `uvicorn backend.main:create_app --factory --host 127.0.0.1` (`local` mode refuses non-loopback hosts by design).
- **Security invariants**:
  - Never commit `.env` or real secrets.
  - All outbound HTTP calls MUST go through `backend/security/http.py` (`safe_get`/`safe_post`) with explicit `ALLOWED_HOSTS` and SSRF private-IP checks.
  - All deep-links MUST pass `shared/deeplink.py` (`validate_deep_link`).
  - No unauthorized scraping adapters — supply must be B2B API, direct partner, Market Pack, or verified deep-link.
