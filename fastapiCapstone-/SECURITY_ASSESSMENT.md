# NetPulse Security Assessment

## Scope and limits

This assessment covers the FastAPI application, its database models and repositories, request/response models, service and route layers, logging, demo-user seeding, and the React frontend's login/session/API integration. It is a source review with isolated automated tests and authenticated browser checks against fixture accounts, not a penetration test or a review of deployment infrastructure, live secrets, or dependency vulnerabilities. Persistent inventory inspection was read-only.

| Area | Classification | Evidence and limits |
|---|---|---|
| Authentication | Implemented | Passwords use Argon2 via `pwdlib`. Login failures are generic `401` responses with `WWW-Authenticate: Bearer`; unknown usernames trigger dummy-hash verification; malformed stored hashes fail safely. JWTs require `sub`, `iat`, and `exp`, use only HS256, and expire after 30 minutes. |
| Authorization | Implemented | Protected requests resolve the user and active state from the database, and use the user's current DB role rather than a token role. Active users can read data; only admins can create devices or change device status. There is no public account-registration route. |
| Demo provisioning | Opt-in and idempotent | `scripts.seed_users` reads local environment variables loaded from ignored `.env`, validates non-placeholder passwords of 12-1024 characters, hashes with the existing Argon2 helper, and creates active `netpulse-admin`/`netpulse-viewer` users only if missing. It never resets an existing password, role, active state, or creation time. Both passwords are validated before inserts; the operation commits atomically and emits counts only. |
| Token lifecycle | Protected | Missing, malformed, tampered, expired, wrong-algorithm, inactive-user, and deleted-user tokens are rejected with a generic challenge. User roles and active state take effect from the database on each request. Signing key rotation invalidates all current tokens. |
| Secrets | Protected with deployment requirement | `JWT_SECRET_KEY` is loaded from ignored `.env` or the environment. If absent, a cryptographically random in-memory secret is generated; tokens will not survive process restarts unless a stable secret is configured. `.env.example` contains placeholders, not a usable production secret. |
| CORS | Restricted | The default allowlist is limited to the two local Vite origins (`localhost:5173` and `127.0.0.1:5173`). Deployments must configure their exact origins. Wildcard origins are rejected; only GET, POST, PATCH and the required request headers are allowed. |
| Security headers | Implemented | Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`. |
| Validation and error handling | Improved | Device IDs are trimmed and bounded to 128 characters; search is bounded to 128 characters; login passwords are limited to 1,024 characters. Validation responses redact sensitive body fields, including malformed JSON body content. Authentication responses do not disclose password/hash values. Existing known device errors remain explicit 404/409 responses. |
| SQL queries | Protected | The SQLAlchemy repository builds queries with ORM expressions and bound values. No raw SQL text construction was found in the reviewed application code. |
| Frontend sessions | In memory only | `AuthProvider` keeps a validated profile and token-bearing API closure in memory. The login page clears password state after each attempt. No tokens/passwords are stored in browser storage, cookies, URLs, or logs. Reload requires login. Dashboard requests do not start until login and profile validation succeed. |
| Frontend authorization UX | Role-aware; backend remains boundary | Username, role, and logout are shown. Viewers have no registration/status controls; admins can use both. API `401` clears the session; `403` produces a permission error without logout. The DB role can change after the profile loads, so the backend remains authoritative even if the UI profile becomes stale. |
| Frontend request lifecycle | Scoped and cancellable | The centralized client accepts only application paths under fixed same-origin `/api`, sends Bearer credentials only to that backend proxy, disables cookie credentials and redirects, and rejects stale session responses. Logout aborts session/mutation requests and unmounts dashboard state. Effect-level controllers cancel obsolete filter/refresh reads. |
| Frontend errors | Safe messages | Login failures are generic. Network, `403`, `422`, malformed responses, and server failures use controlled messages rather than raw server details or validation inputs. |
| XSS | React escaping retained | Login, profile, inventory, and alert data are rendered through normal JSX interpolation, not unsafe HTML insertion. No frontend secrets were introduced. |
| Probe behavior | No mutation | The probe is simulated and only returns a reachability-shaped result. It does not update device state or alerts; the route remains protected as an authenticated read. |
| Logging | Protected for credentials | Authentication request bodies and passwords are not logged. The existing structured logger redacts sensitive top-level fields, fingerprints device IDs, and excludes exception messages/source lines/locals from traces. Redaction remains non-recursive for arbitrary log events, and Uvicorn access logs are separate. |

## Route access matrix

| Route | Access |
|---|---|
| `GET /health`, `POST /auth/login` | Public |
| `/docs`, `/redoc`, `/openapi.json` | Public local API documentation |
| `GET /auth/me` | Active authenticated user |
| `GET /devices`, `/devices/summary`, `/devices/{device_id}`, `/devices/{device_id}/probe` | Active authenticated user |
| `GET /alerts`, `GET /analytics/devices` | Active authenticated user |
| `POST /devices`, `PATCH /devices/{device_id}/status` | Active admin only |

## Test evidence

The full backend suite passed: **108 passed**. It covers valid/invalid login, malformed password hashes, dummy verification for unknown users, individually required/expired/tampered/wrong-algorithm tokens, missing authorization, inactive/deleted users, safe profile output, current-role enforcement, admin writes, viewer read/write permissions, protected route coverage, input validation and compatibility with existing longer IDs, CORS allow/deny and preflight, security headers on authentication errors, malformed-body/password-log redaction, and existing persistence/transaction/probe behavior. New seed tests verify initial inserts, repeat skips, exact preservation of existing hashes/roles/active flags/timestamps, safe output, invalid/missing configuration, and the full seeded-account authorization flow. A SQL-syntax login regression check verifies input is treated as data. The test runner emitted one Starlette deprecation warning about `httpx` with `starlette.testclient`; it did not fail the suite.

Authentication/API tests use isolated temporary SQLite databases. Both live `python -m scripts.seed_users` invocations safely exited because local `.env` passwords were absent. This is not a successful live seed claim. The persistent database already contained two users from the preceding local provisioning request; no existing accounts or inventory were changed here. In isolated databases, first seed inserted two and second seed skipped two, including CLI-output verification. Passing tests do not guarantee security in deployment.

## Frontend integration verification

- `npm run build` and `npm run lint` passed. Five Node API-client tests passed: backend/proxy scoping, Bearer behavior, 401 versus 403, safe validation/network failures, stale-response rejection, and invalid JSON.
- Browser verification used an isolated empty in-memory backend and a temporary Vite proxy, not the persistent database. Login made no API requests before submission. An unknown-user submission returned `401` without Authorization; only `/api/auth/login` was called, with no profile or dashboard requests. The page stayed on login with a generic error, cleared its password, and stored no local/session data.
- Show/hide password worked. At 375px wide, there was no horizontal overflow and the sign-in button was visible.
- Live preflight checks confirmed both `http://localhost:5173` and `http://127.0.0.1:5173` match the configured CORS allowlist. The unchanged backend probe and its tests confirm that it is simulated and read-only; the dashboard never calls it to perform writes.
- Persistent row counts before and after this work: **devices 0, alerts 0, users 2**. Device/alert row snapshot checksums matched. No persistent users were overwritten.

Additional authenticated browser verification used a temporary-file SQLite database seeded by the new helper and the unchanged frontend with a temporary proxy: both roles signed in, admin registration controls and a status update were verified, viewers lacked write controls, logout cleared dashboard state, refresh returned to login, and storage stayed empty. The viewer dashboard at 375px had no document-level horizontal overflow. Actual credential-free screenshots of admin, viewer, mobile viewer, and mobile login were captured in local session artifacts. The browser writes affected only the temporary database. An initial single-connection in-memory helper failed under concurrent dashboard reads; switching that helper to temporary-file SQLite resolved the test setup issue. Pointer automation intermittently intercepted clicks, so logout and a subsequent sign-in used keyboard activation.

## Running application and pending work

The backend is running on `127.0.0.1:8001`; the existing frontend on `127.0.0.1:5173` now proxies to it. Health returned 200 and the proxied unauthenticated profile route returned 401. Both configured port-5173 frontend origins passed preflight checks. Temporary browser validation helpers were stopped afterward. An older backend on port 8000 was not repurposed; use the documented 8001 port.

**Pending:** set the two demo password variables locally in ignored `.env` and rerun the seeder twice; existing users will still be skipped. Re-verify live persistent-account logins using their existing passwords, without sending secrets in chat. Changing seed passwords does not reset existing users. Also pending: logout/re-login with deliberately delayed requests, interactive 401/403 rendering, filter-refresh edge cases, cross-browser behavior, and a full accessibility audit. Client tests verify error/cancellation rules and isolated backend tests verify authorization independently.

## Review outcome and operational limitations

The requested source security review reported no high-confidence exploitable findings in the reviewed controls. This does not certify the deployment or its dependencies. ORM queries remain parameterized; React retains escaped JSX rendering; credential bodies/tokens are not logged. Logging redaction remains top-level for arbitrary structured events. Git checks confirmed `.env` and `.env.local` are ignored, no real environment file is tracked, and only placeholders are present in `.env.example`.

This local HTTP setup provides **no MFA, refresh-token flow, per-token revocation/denylist, password-reset flow, or production rate limiting**. Logout clears browser memory only: a copied JWT remains usable until expiry unless its user is disabled/deleted or the signing key changes. Use TLS, stable securely managed signing keys, deployment-specific origin/proxy configuration, and appropriate identity/abuse controls before nonlocal deployment. No Ruff, Bandit, or SonarQube was installed, and no commit was created.
