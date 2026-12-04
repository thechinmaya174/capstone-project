# NetPulse dashboard

Start the FastAPI backend on `127.0.0.1:8001` from the `fastapiCapstone-` directory as described in its README. Then run:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` or `http://127.0.0.1:5173` (the exact URL printed by Vite). These two port-5173 frontend origins are allowed by the backend's default CORS configuration. If port 5173 is occupied, use the existing server or explicitly configure any different origin in backend `CORS_ORIGINS`; do not broaden it to `*`.

## Sign-in and session behavior

The responsive NetPulse login page is the only screen mounted before authentication. It provides labeled username/password fields, show/hide password, loading feedback, and a generic error for all failed sign-in attempts. There is no public account registration. For opt-in local accounts, set `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` in the ignored backend `.env` locally, never in chat, and run `python -m scripts.seed_users` from the backend directory. See the [backend instructions](../fastapiCapstone-/README.md#local-demo-accounts). Existing users are never overwritten.

The client sends JSON to `POST /api/auth/login`, then validates the account using `GET /api/auth/me` with the returned Bearer token. Vite strips `/api` and forwards to FastAPI on `127.0.0.1:8001`, so these map to `/auth/login` and `/auth/me`. The dashboard mounts and begins protected inventory/analytics requests only after both requests succeed.

JWTs and profiles exist in memory only. Tokens and passwords are never written to local storage, session storage, cookies, URLs, or logs. Password state is cleared after each attempt. Refreshing the page requires sign-in again. Log out clears the session, aborts its requests, and unmounts inventory, alerts, analytics, filters, registration forms, and other dashboard state. Stale responses cannot repopulate the next session.

The header displays the signed-in username and role:

- **Viewer:** can read inventory, alerts and analytics, and use search/status/type filters. Registration and status-write controls are not rendered.
- **Admin:** can also register devices and switch a device online/offline. Successful writes refresh inventory, counts, and alert analytics.

These controls are a UX restriction, not authorization: FastAPI checks the current active user and database role on every protected request. A `401` clears the session and returns to login; a `403` displays a permission error without logging out. Validation (`422`) and network failures use safe messages, not raw server errors. Existing records remain readable even when their IDs exceed the new-device limit.

The centralized API client only accepts application paths under the fixed same-origin `/api` backend proxy. It adds Bearer credentials only there, omits cookie credentials, and rejects redirects. For production, configure an equivalent same-origin reverse proxy for `/api`; **Vite's development proxy is not a production proxy**. Do not put signing secrets or other backend credentials in `VITE_*` variables or the frontend bundle.

The backend probe is a simulated authenticated read and changes neither devices nor alerts. The dashboard does not invoke it or use it for status changes; admin status changes use `PATCH /api/devices/{device_id}/status`.

## Validation

```sh
npm run build
npm run lint
npm test
```

`npm run build` runs the TypeScript checks and production build. Client tests use Node's built-in TypeScript stripping and test runner (verified with Node 24), without extra test dependencies.

Verified for this change:

- Production build and lint passed; 5 API-client tests passed (proxy scoping, Bearer behavior, 401/403, safe 422/network errors, cancellation, and invalid JSON).
- Backend suite: 108 tests passed, with one pre-existing Starlette/httpx deprecation warning.
- Browser against an empty, isolated in-memory backend: login rendered; zero API requests before submitting; unknown-user login returned `401` without a Bearer header; only login was requested, not profile/inventory/analytics. The error stayed generic, password was cleared, show/hide worked, and local/session storage remained empty.
- At a 375px viewport the sign-in button remained visible and there was no horizontal overflow. Both configured port-5173 CORS origins returned successful preflight responses.
- Persistent database counts before/after this seeding task: devices **0**, alerts **0**, users **2**. These users existed before this task; no persistent records changed. Live `.env`-based seeding safely stopped because no local `.env` had been supplied.

Additional browser checks used a seeded temporary SQLite database: admin and viewer login/profile transitions succeeded; admin registration controls and status updates worked; viewer write controls were absent; logout removed dashboard state; refresh required login again. Viewer layout at 375px had no document-level horizontal overflow, and credential-free admin/viewer/mobile/login screenshots were captured as local session artifacts. The initial single-connection in-memory browser helper encountered concurrency errors; it was replaced with a temporary-file SQLite database before successful verification. This was a test-helper issue, not the persistent application database.

Pending checks: re-verifying persistent accounts with locally supplied `.env` passwords, logout during deliberately delayed in-flight requests, interactive 401/403 rendering, filter refresh edge cases, and broader browser/keyboard/screen-reader coverage. Browser pointer automation occasionally intercepted clicks; keyboard activation was used for logout and subsequent sign-in. Client tests verify cancellation and 401/403 handling; isolated backend tests verify authorization independently.

Local HTTP is for training only. There is no MFA, refresh-token flow, server-side per-token revocation, password reset, or production login rate limiting. Browser logout does not invalidate a copied JWT before its expiry. Do not expose this setup publicly.
