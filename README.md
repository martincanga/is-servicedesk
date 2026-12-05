# Incident Management API

Python 3.11+, Flask 3, SQLAlchemy 2 and PostgreSQL via psycopg 3.
The approved contract is in `docs/API_SPEC.md` and `docs/openapi.yaml`.

## Run

From the repository root (Docker Compose is required):

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
docker compose up -d --wait postgres
python -m app.backend.db.setup
flask --app app.backend create-user --name 'Ana' --email 'ana@example.com'
flask --app app.backend run
```

`create-user` prompts for and confirms the password, then stores a Werkzeug
hash. Email addresses are stored and matched exactly as supplied. Keep the
JWT secret stable between restarts; changing it invalidates issued tokens.
`init-db` creates missing tables, PostgreSQL enums and indexes, including the
DDL defaults and foreign-key deletion rules. It is safe to repeat but does
not migrate existing tables. Schema creation uses the administrator credentials only through the setup command.
The Flask server is for local development.

The root `.env` configures the `servicedesk` database and JWT secret. The app
loads it automatically; existing environment variables take precedence.
`DATABASE_URL` uses the dedicated `servicedesk_app` runtime role, with data
access to the three application tables and their sequences. It has no superuser,
role-creation, database-creation, replication, or row-security bypass privileges.
It does not own the schema or application tables and cannot create tables there.
`POSTGRES_USER` and `POSTGRES_PASSWORD` are administrator credentials used by
Docker and `python -m app.backend.db.setup` for provisioning. The API connects
only through `DATABASE_URL`. Rerun setup after initializing a fresh data folder.
Docker Compose reads the PostgreSQL settings from the same file. Database data
persists in `app/backend/db/postgres/`, bind-mounted to the PostgreSQL container.
Both `.env` and the database data directory are excluded from Git.

Use `docker compose down` to stop the database; its data remains on disk.
PostgreSQL initializes the database and credentials only when the data directory
is empty. If changing the host port, update both `POSTGRES_PORT` and `DATABASE_URL`.

Log in using `POST /api/auth/login` with JSON `email` and `password`.
Use `Authorization: Bearer <access_token>` for incidents/comments and
`Authorization: Bearer <refresh_token>` for `POST /api/auth/refresh`.
Access tokens last one hour; refresh tokens last 30 days. Their `sub` is the
user ID encoded as a string, as specified by the route outline.

## Verify

```sh
pip install -r requirements-dev.txt
export TEST_DATABASE_URL='postgresql+psycopg://test-owner:password@localhost:5432/test_database'
python -m pytest -q
```

Tests require real PostgreSQL and create a unique temporary schema per test,
start a real HTTP server on an ephemeral localhost port, and remove their
schemas afterwards. They never drop existing application tables. The test role
must be allowed to create schemas; use a separate test database and role, since
the runtime role intentionally cannot create schemas. Without `TEST_DATABASE_URL`, tests skip.

Coverage includes user creation/login/refresh, JWT lifetimes and error bodies,
all incident/comment operations, full PUT replacement and timestamp refresh,
pagination and ordering, malformed input, missing/invalid/expired/wrong-type
JWTs, SQL defaults, both foreign-key deletion rules, and server-error rollback.
Successful response bodies are validated against `docs/openapi.yaml`.

## Structure and implementation choices

- `app/backend/__init__.py`: application factory and environment configuration.
- `app/backend/db/models.py`: specified models, enums, serialization and password hashing.
- `app/backend/api/auth.py`, `app/backend/api/routes.py`: the two specified blueprints.
- `app/backend/api/validation.py`, `app/backend/api/errors.py`: input checks and shared JSON errors.
- `app/backend/db/cli.py`: schema initialization and user creation.
- `tests/test_api.py`: repeatable real HTTP/PostgreSQL integration checks.

The schema is managed with SQLAlchemy `create_all` for this small initial
project. Server defaults and the comments index name match the supplied DDL.
Ordering uses the ID to break equal timestamp ties. PUT explicitly refreshes
`updated_at`, even when the submitted values are unchanged. Description and
comment validation uses the OpenAPI minimum length without trimming content.
Unexpected errors are logged on the server and return a generic JSON message.
