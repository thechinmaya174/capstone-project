# NetPulse Device API

NetPulse is a training FastAPI application for registering network devices, tracking their status, and generating offline alerts. It demonstrates layered design, async programming, SQLite persistence, transaction handling, testing, and structured logging.

## Setup and run

Run these commands from this directory (`fastapiCapstone-`), using a Python version that supports the project's type syntax (Python 3.10 or later):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

On macOS or Linux, activate the environment with `source .venv/bin/activate` and copy the environment template with `cp .env.example .env`. Generate a secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and replace the `JWT_SECRET_KEY` placeholder in `.env`. The application generates a strong, process-local secret if none is configured, but tokens will stop working after a restart; configure a stable secret for local use and deployments. `.env` is ignored by Git. Never deploy with the example placeholder. Set `CORS_ORIGINS` to the exact comma-separated frontend origins; local Vite defaults are `http://localhost:5173` and `http://127.0.0.1:5173`.

The dependencies include FastAPI 0.121 or newer, SQLAlchemy 2.x, Uvicorn, Pydantic, PyJWT, `pwdlib[argon2]`, python-dotenv, pytest, httpx (for FastAPI's TestClient), and structlog.

Open [Swagger UI](http://127.0.0.1:8001/docs) to try the endpoints, or view the [OpenAPI document](http://127.0.0.1:8001/openapi.json). `--reload` is intended for development.

The [React frontend](../frontend/README.md) provides an in-memory login session and role-aware dashboard. Its fixed `/api` Vite proxy targets port 8001 and maps `/api/auth/login` and `/api/auth/me` to this backend. No protected dashboard requests start before login/profile validation. Viewers have read-only controls; admins can register devices and change status, with authorization still enforced here.

## Local demo accounts

Edit the ignored `.env` **locally**, never in chat or source code. Set `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` to unique non-placeholder passwords of 12-1024 characters (at least 12 excluding surrounding whitespace). The checked-in `.env.example` contains placeholders only. Set a strong random `JWT_SECRET_KEY` locally as well; do not copy the example secret into a running deployment.

From this directory, using the existing virtual environment, run:

```sh
python -m scripts.seed_users
python -m scripts.seed_users
```

In an empty users table, the first invocation reports `Inserted: 2; skipped: 0`; the second reports `Inserted: 0; skipped: 2`. The accounts are `netpulse-admin` (admin) and `netpulse-viewer` (viewer), active when newly created. Passwords are stored only as Argon2 hashes. The command prints counts, never passwords or hashes. It validates both passwords before staging inserts and commits the seed in one transaction. Existing users are skipped without changing their password, role, active state, or creation time. Changing `.env` passwords is **not** a password reset for existing users. Devices and alerts are untouched.

This workspace already had both accounts before this seeding task. The local `.env` was absent during verification, so both live seed invocations stopped with a safe configuration error; no existing users were overwritten. Isolated tests and browser verification used temporary databases and fixture accounts, not the persistent credentials.

## API walkthrough

The local Swagger UI is public. Authenticate with `POST /auth/login` and use the returned bearer token for protected requests. There is no public registration route; local demo provisioning is opt-in through the seeder above. Test-suite and browser-write checks use isolated databases, not the persistent inventory.

| Access | Routes |
|---|---|
| Public | `GET /health`, `POST /auth/login`, and local `/docs`, `/redoc`, `/openapi.json` |
| Any active authenticated user | `GET /auth/me`; `GET /devices`, `/devices/summary`, `/devices/{device_id}`, `/devices/{device_id}/probe`, `/alerts`, and `/analytics/devices` |
| Admin only | `POST /devices` and `PATCH /devices/{device_id}/status` |

Unauthenticated or invalid-token requests receive a generic `401` with `WWW-Authenticate: Bearer`. A viewer can read protected data but receives `403` for either admin write. The role is re-read from the database for every request, so inactive/deleted users and changed roles take effect immediately. Access tokens use HS256 and expire after 30 minutes.

In Swagger UI, use **Try it out** and **Execute** for each request:

1. As an admin, `POST /devices` with the following body creates a device and returns `201`:

   ```json
   {
     "device_id": "router-01",
     "name": "Main router",
     "device_type": "router",
     "ip_address": "192.168.1.10",
     "status": "online"
   }
   ```

2. Any authenticated user can use `GET /devices` to list devices and `GET /devices/router-01` to read one. `GET /devices/summary` reports the total, online and offline counts, and sorted unique device types.
3. As an admin, use `PATCH /devices/router-01/status` with `{"status": "offline"}` to update the device. `GET /alerts` then shows the offline alert.
4. `GET /devices/router-01/probe` runs a **simulated** async probe; it does not change the device or alerts. `GET /health` returns `{"status": "ok"}` without authentication.

The `device_id` is trimmed and limited to 1–128 characters; `device_type` must be `router`, `switch`, or `server`; `ip_address` must be IPv4; and `status` is `online` or `offline`, defaulting to `online`. Login usernames are limited to 64 characters and passwords to 1–1,024 characters. Duplicate IDs return `409`, missing devices return `404`, and invalid input returns `422`.

`GET /devices` returns a JSON list sorted by `device_id`. Optional `status` and `device_type` filters combine with a case-insensitive `search` substring (up to 128 characters) over the ID, name, and IP address. `limit` must be 1–100 and `offset` must be nonnegative. Without either pagination parameter all matches are returned; with only `offset`, the default page size is 50.

To insert 15 sample devices into the same SQLite database used by the app, run from this directory:

```powershell
python -m scripts.seed_devices
```

The script uses stable `netpulse-demo-*` device IDs, skips IDs that already exist without modifying them, and reports inserted and skipped counts. Its sample IP addresses are documentation-only addresses, not real probe targets. Run it from the same working directory as the server so both use the same database.

An alert is created only on an **online-to-offline transition**. Registering an already-offline device or repeating an offline update does not create an alert. Returning online and going offline again creates a new alert.

There is no public DELETE endpoint. To demonstrate all four CRUD operations without changing the app database, run:

```powershell
python -m examples.sqlite_crud_demo
```

The demo creates its own temporary SQLite database and deletes only its sample device. To compare sequential and concurrent simulated probes, run `python -m examples.async_probe_demo`.

## Persistence and architecture

The HTTP routes call `DeviceService`, which uses the `DeviceRepository` protocol. The active `SQLAlchemyDeviceRepository` stores devices and alerts in SQLite; the in-memory implementation is retained for tests and comparison. Pydantic models define the API contracts, while ORM rows remain in the database layer.

On startup, SQLAlchemy creates missing tables using `Base.metadata.create_all`. This includes the `users` table used by the authentication groundwork and does not replace the SQLite database or the existing `devices` and `alerts` tables. The SQLite URL is `sqlite:///./netpulse.db`, so the database location depends on the **working directory** used to launch Uvicorn. Restarting from the same directory preserves devices and alerts. This beginner lab has no migration framework; `create_all` does not migrate existing tables.

The user persistence model stores a uniquely indexed username, an Argon2 password hash, an `admin` or `viewer` role, an active flag, and a UTC creation timestamp. `app.schemas` defines request/response data shapes (`LoginRequest`, `UserResponse`, and `TokenResponse`); `UserResponse` intentionally excludes the stored password hash. Login uses a dummy hash verification for unknown users, malformed stored hashes fail safely, and no password is returned in validation or authentication errors. `app.config` loads `.env`, fixes JWTs to HS256 with 30-minute expiration, and restricts CORS to configured origins and the required methods/headers. If `JWT_SECRET_KEY` is absent, a cryptographically random secret is generated in memory; setting it in the ignored `.env` is required for tokens to survive application restarts.

Each request uses a function-scoped session. The session dependency commits once on successful completion, rolls back on an exception, and closes the session. A status change and its offline alert are staged in the same transaction, so a failed transaction persists neither. Repository methods do not commit.

`netpulse.db` and its SQLite sidecar files are ignored by Git. Do not include them in a submission. `__pycache__` is also ignored for new files, although some historical bytecode files are already tracked in this repository.

## Structured logging and request IDs

Application logging defaults to INFO and uses named `netpulse` loggers integrated with standard Python logging. Structlog emits JSON events with `event`, `level`, `timestamp`, and, for HTTP requests, `request_id`. A valid registration request emits `device_registration_requested`, including on a duplicate; after the insert is staged it emits `device_registered`. Actual status transitions emit `device_status_changed` with previous and new statuses, and an online-to-offline transition also emits `offline_alert_created` when the alert is staged. These events occur **before transaction commit**, so they do not prove the writes were persisted. A duplicate or missing device emits one `device_error` WARNING with the error type. Device events use a SHA-256 fingerprint for `device_id`, not the raw ID.

Each request emits one `request_completed` event with its method, route template (or path if unmatched), status code, and elapsed milliseconds measured through response creation, not response streaming. Query strings and bodies are excluded; unmatched paths are logged as supplied, so clients should not put secrets in paths. Unexpected exceptions emit a `request_failed` ERROR with the exception type and stack locations, omitting exception messages, source lines and local variables; the exception is re-raised and the completion event records status 500.

Clients may supply one `X-Request-ID` containing 1–64 ASCII letters, digits, underscores, or hyphens. Missing, invalid, or repeated values are replaced with a generated UUID. The chosen value is bound to the request's logging context and returned in the response header. Context is cleared after the request.

For example, the following application events illustrate a successful status update (timestamps and duration are illustrative):

```json
{"event":"device_status_changed","level":"info","timestamp":"2026-12-01T07:18:31Z","request_id":"lab-trace-401","device_id":"ea335d8c533a143f18910ace1827deb9474c69696bbb457f5aae1a6793e617ce","previous_status":"online","status":"offline"}
{"event":"offline_alert_created","level":"info","timestamp":"2026-12-01T07:18:31Z","request_id":"lab-trace-401","device_id":"ea335d8c533a143f18910ace1827deb9474c69696bbb457f5aae1a6793e617ce"}
{"event":"request_completed","level":"info","timestamp":"2026-12-01T07:18:31Z","request_id":"lab-trace-401","method":"PATCH","path":"/devices/{device_id}/status","status_code":200,"duration_ms":26.2}
```

`request_id` correlates events from a request, while the `device_id` fingerprint identifies the device across requests. Clients should use a different request ID for each request: reusing one makes events from separate requests indistinguishable by ID alone. INFO records normal workflow and request completion, WARNING records handled duplicate or missing-device errors, and ERROR records unexpected failures.

As a last-resort safety net, the JSON logging pipeline masks values of top-level fields named `password`, `token`, `api_key`, `authorization`, or `secret`, matched case-insensitively. It does not inspect nested structures or redact values embedded in messages or other field names. Developers must still avoid logging whole request bodies, personal data, and nested sensitive structures. Uvicorn's separate access logs are not covered by this processor and may include request URLs; avoid putting secrets in URLs and configure server logging appropriately.

## ASGI and WSGI

Uvicorn is the ASGI server and FastAPI provides the ASGI application. ASGI supports asynchronous endpoints, such as the simulated probe, unlike the older synchronous WSGI interface. In this small lab, the async probe currently performs a synchronous SQLAlchemy lookup on the event loop, which can block it; for production, move that lookup to a sync route or worker thread, or use an async database driver.

## Tests

From this directory, run:

```powershell
python -m pytest -q
```

The suite covers API responses, summary and alert rules, repository behavior, persistence across sessions, rollback atomicity, structured logging, request-ID validation and isolation, user uniqueness/schema safety, and authentication/authorization behavior, including TestClient requests. Auth tests cover valid and invalid login, malformed hashes, required/expired/tampered/wrong-algorithm tokens, inactive/deleted users, profile redaction, admin/viewer route permissions, validation, CORS, security headers, and password redaction. SQLite tests use isolated temporary databases rather than the normal `netpulse.db`. The original in-memory service and no-side-effect probe tests remain part of the suite.

## Submission evidence

Submission evidence is kept locally in the repository's ignored `submissions/` directory, rather than committed to the repository. Do not include database files, credentials, or personal data in submissions.

## Security verification and limits

The latest backend suite passed **108 tests**; frontend production build, lint, and **5 client tests** passed. Backend tests verify seed idempotency/non-overwrite, safe profiles, admin writes, viewer denials, token lifecycle, input validation, CORS/headers, and redaction. Isolated browser checks verified admin/viewer login, role controls, admin status updates, logout, refresh-to-login, and mobile layout. Credential-free screenshots are saved as local session artifacts, not in source control. Persistent counts stayed at **0 devices, 0 alerts, 2 users**.

Both `http://localhost:5173` and `http://127.0.0.1:5173` are allowed frontend origins. The local backend runs on port 8001 and the frontend on port 5173. Live `.env`-based seeding and re-verifying the persistent accounts remain pending local password configuration. See [SECURITY_ASSESSMENT.md](./SECURITY_ASSESSMENT.md) for precise evidence and remaining browser checks.

This is a local HTTP training app, not a production-ready identity system. There is no MFA, refresh-token flow, per-token revocation/logout denylist, password-reset flow, or production login rate limiting. Browser logout discards the client token but does not revoke a copied token; it can remain valid until expiry unless the user is disabled/deleted or the signing key changes. Use TLS and appropriate deployment controls before any nonlocal use.
