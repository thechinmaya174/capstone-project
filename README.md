# NetPulse: modern application development training

This repository contains the NetPulse FastAPI capstone exercises: a network-device API developed through hands-on work on application structure, asynchronous programming, SQLite persistence, and structured logging.

The backend is in **[fastapiCapstone-/](./fastapiCapstone-/)**. Run backend commands from that directory, not the repository root. See its [README](./fastapiCapstone-/README.md) for setup, API examples, testing, architecture, and limitations. The React device dashboard is in **[frontend/](./frontend/)**; see its [README](./frontend/README.md) for startup instructions.

## Training progression

1. **API foundations:** Pydantic device and alert schemas, FastAPI routes, a service layer, a repository contract, and an in-memory implementation.
2. **Async programming:** a simulated asynchronous device probe and a standalone sequential-versus-concurrent timing example.
3. **SQLite persistence:** SQLAlchemy models, a request-scoped unit of work, persistent devices and alerts, atomic status transitions, and isolated database tests.
4. **Observability:** standard logging integration with structlog JSON events and validated request IDs for correlating application logs.
5. **Authentication and authorization:** Argon2 passwords, short-lived JWTs, database-backed roles, an in-memory authenticated React dashboard, and an opt-in idempotent demo-user seeder configured through ignored local environment settings.

The original API uses SQLite by default; the in-memory repository remains available for tests and learning. The application is a training lab, not a production deployment template.

## Submission evidence

Submission evidence is stored locally in the Git-ignored `submissions/` folder. It is not included in repository clones. Avoid including databases, credentials, or personal data in submissions.

Do not submit `netpulse.db` or other local database files. They are ignored by Git.
