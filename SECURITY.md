# Security Policy — Alternative Taxi Global

## Security-First Mandate

Security and privacy are baseline architectural invariants across every layer of this platform—from global input validation and SSRF protection to PII-conscious logging and encrypted storage.

---

## 1. Threat Model

| Threat | Vector | Mitigation |
| :--- | :--- | :--- |
| **Secret / API key leakage** | Committed to git, leaked in logs, or exposed in API errors | `.gitignore` blocks `.env`, TruffleHog CI scan, fail-fast Pydantic `Settings`, `SecretStr` wrapping, secret scrubbing for `structlog` events, generic error envelopes with correlation IDs. |
| **SSRF (Server-Side Request Forgery)** | Malicious or redirected provider URL hits internal network or cloud metadata (`169.254.169.254`) | Strict per-provider host allowlist in `backend/security/http.py`, DNS-resolution validation rejecting private/loopback/link-local/reserved IPs, `follow_redirects=False`, mandatory TLS (`verify=True`). |
| **Injection via address / query input** | Control chars, SQL injection, oversized payloads, or Unicode spoofing | Pydantic v2 validation, NFKC normalization + control-character stripping, explicit min/max bounds (`2..500` chars), SQLAlchemy ORM parameterised queries only. |
| **Open redirect / malicious deep-link** | Untrusted URL opened by mobile/desktop OS | Deep-links are constructed exclusively from static per-provider templates and validated by `shared/deeplink.py` (`validate_deep_link`) against explicit scheme & host allowlists and 2048-char limit. |
| **PII exposure in logs or caches** | Raw user addresses, exact coordinates, or tokens written to logs or persistent caches | HTTP client request logging is suppressed and query strings are stripped from Uvicorn access logs; `structlog` events are also redacted. Exception tracebacks are not redacted, so treat logs as sensitive; cache keys use quantized geohashes (~150m grid) with short TTLs. |
| **Weak local encryption** | Predictable keys derived from hostname (`platform.node()`) | Random 256-bit Fernet keys stored in OS-native secure storage (`keyring`: macOS Keychain, Windows DPAPI, Linux Secret Service) or injected via KMS/Secret Manager in cloud mode. SQLite files receive `0600` permissions immediately upon creation. |
| **Insecure network binding** | Local backend accidentally exposed on LAN (`0.0.0.0`) | Startup invariant in `backend/config.py` refuses to start in `local` mode unless host is `127.0.0.1` or `::1`. CORS never permits `*`. |
| **Watch companion spoofing** | Rogue local process queries `/v1/watch/` endpoints | Constant-time token verification (`hmac.compare_digest`) against a minimum 32-char pairing token on every `/v1/watch/` request; watch stores no persistent route history. |
| **API bill exhaustion / DoS** | High-volume automated requests hitting upstream geocoding/quote APIs | Sliding-window per-client rate limiter + per-provider async timeouts + circuit breakers. |
| **Dependency supply-chain CVE** | Vulnerable or unpinned third-party library | Exact version pinning in `requirements.txt`, `pip-audit`, `bandit`, `mypy --strict`, and `ruff` enforced on every PR. |
| **Legal / ToS / GDPR non-compliance** | Unauthorized scraping of ride-hailing apps in EU/global markets | Unauthorized scraping ("Level B") is prohibited. Supply comes strictly from APIs used with the operator's own credentials (currently only an optional Mozio adapter), Market Pack estimates, and allowlisted deep links. |

---

## 2. What Data Is Stored Locally & How It Is Protected

- **User preferences** (preferred providers, filters, sort order, display currency, home/work addresses) (local mode only; the API is disabled in cloud mode) are stored in SQLite inside the OS app data directory (`platformdirs`) with `0600` file permissions.
- **Sensitive fields (`home_address`, `work_address`)** are encrypted at rest with authenticated encryption (Fernet) using a random key stored in the OS keychain/keyring (or KMS in cloud mode).
- **Route and FX caches** store only coarsened geohash keys and short-TTL non-personal fare/FX estimates.

---

## 3. What Data Is Transmitted Externally & When

- **Geocoding / Routing (when `OFFLINE_MODE=false`):** Only the query string or origin/destination coordinates needed to resolve a route are sent to the configured geocoder/router (default: OSM Photon + OSRM). No user identifiers are attached.
- **FX Conversion (when `OFFLINE_MODE=false`):** Daily currency exchange rates are fetched from `api.frankfurter.dev` (zero user data sent).
- **B2B Aggregators (when enabled via API key):** Only trip coordinates, passenger count, and pickup timestamp are sent to the configured provider (currently only Mozio) over TLS 1.2+.
- **Offline Mode (`OFFLINE_MODE=true`):** Zero outbound network requests are made; all estimates come strictly from local Market Packs.

---

## 4. Known Limitations

- **Market Pack estimates vs. live dynamic surge:** Ride-hailing apps (Uber, Bolt, Grab, etc.) use proprietary real-time dynamic pricing. Market Pack estimates show estimated ranges and estimated municipal maximums, not guaranteed checkout prices. The bundled figures have not been independently verified.
- **Local single-user threat model:** Running in `local` mode does not protect against malware or privileged attackers already running under the same OS user account.
- **Live quote availability:** Live Mozio quotes require your own Mozio API credentials; without them, the engine falls back to Market Pack estimates + allowlisted deep links.
- **DNS rebinding window:** While DNS results are validated against private IP ranges before connecting, cloud deployments should additionally enforce egress firewall rules at the VPC/container layer.

---

## 5. Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

1. Use GitHub's **Private Vulnerability Reporting** ("Security" -> "Report a vulnerability"), or
2. Email the security maintainer directly at `firat.barca@hotmail.com` with steps to reproduce, impact assessment, and affected files/versions.

We aim to acknowledge reports within 48 hours and publish a fix or mitigation guidance within 7 days for HIGH/CRITICAL issues.

---

## 6. Out of Scope

- Physical compromise of an unlocked device or rooted/jailbroken mobile OS.
- Vulnerabilities within third-party provider mobile apps or external provider infrastructure.
- Social engineering or phishing attacks against end users.
