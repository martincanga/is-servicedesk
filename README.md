# IS - Service Desk

<img width="1600" height="1000" alt="screenshot-rocks" src="https://github.com/user-attachments/assets/df898306-5ef3-45d2-b90a-5e3233c12687" />
<br />
<br />

## Intro
Incident tracking with comments: a Flask + PostgreSQL JSON API (`api/`) and a
static Astro + Tailwind frontend (`web/`). `tests/` holds the API tests
(`tests/api/`) and the Selenium suite (`tests/e2e/`), `deploy/` the server
files, and `data/` the local database. The contracts live in `docs/`:
`API_SPEC.md` and `openapi.yaml` for the API, `FRONTEND_SPEC.md` for the web
app, and `DEPLOYMENT_SPEC.md` for production.

## Setup

Requires Python 3.11+, Docker Compose, Node.js 24 (see `web/.nvmrc`) and pnpm.

Create a `.env` in the repository root. Flask and Docker Compose both read it,
and existing environment variables take precedence:

| Variable | Purpose |
|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database and administrator account, used only by Docker and the setup command |
| `POSTGRES_PORT` | Host port for PostgreSQL (default 5432); keep it in sync with `DATABASE_URL` |
| `DATABASE_URL` | `postgresql+psycopg://` URL for the API's own limited role, which must differ from `POSTGRES_USER` |
| `JWT_SECRET_KEY` | Token signing key; changing it invalidates every issued token |

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
docker compose up -d --wait postgres
python -m api.db.setup
flask --app api create-user --name 'Ana' --email 'ana@example.com'
```

`db.setup` creates the schema and the runtime role, which can read and write the
application tables but cannot change the schema. PostgreSQL only initializes
when its data folder (`data/postgres/`) is empty, so rerun setup after
wiping it. `docker compose down` stops the database and keeps the data.

## Development

```sh
flask --app api run                   # API on http://127.0.0.1:5000
cd web && pnpm install && pnpm dev    # web app on http://127.0.0.1:4321
```

The Astro dev server proxies `/api` to Flask, so the browser only talks to one
origin.

## Production

[`deploy/README.md`](deploy/README.md) installs the app step by step on Ubuntu
Server 26.04, following `docs/DEPLOYMENT_SPEC.md`. In short: the API runs under
Gunicorn rather than `flask run`, the frontend is built with `pnpm build`
(type-checks, then writes `web/dist`), and nginx serves `web/dist` with `/api`
proxied to the API. `deploy/` holds every server file: the nginx site, the
systemd unit, backups, and the Prometheus and Grafana configuration. Updates
run `sudo /srv/servicedesk/deploy/deploy.sh`. TypeScript is pinned to 6 because
the Astro checker does not support TypeScript 7 yet.

The API serves Prometheus metrics at `/metrics`: request counts and durations
by method, endpoint and status. Under Gunicorn, the systemd unit sets
`PROMETHEUS_MULTIPROC_DIR` so the endpoint adds up all workers. nginx does not
expose it.

## Tests

### API

```sh
pip install -r requirements-dev.txt
export TEST_DATABASE_URL='postgresql+psycopg://test-owner:password@localhost:5432/test_database'
python -m pytest tests
```

Each test runs a real HTTP server against its own temporary schema, and success
responses are checked against `docs/openapi.yaml`. Use a separate test role that
can create schemas, since the runtime role cannot. Without `TEST_DATABASE_URL`,
the tests are skipped. Pass `tests` explicitly: pytest cannot read the database
data folder.

#### [API Docs](https://martincanga.github.io/is-servicedesk/)

### Browser

Requires Java 21 (via `JAVA_HOME`), Maven, Chrome, Firefox, a desktop session,
and the development stack above running. From the repository root:

```sh
.venv/bin/python tests/e2e/run-local.py
```

This reads the root `.env` and runs the Selenium suite (`mvn test` in
`tests/e2e`) in visible Chrome and Firefox windows. To run Maven directly, set
`E2E_BASE_URL`, `E2E_JDBC_URL`, `E2E_DB_USER` and `E2E_DB_PASSWORD` yourself;
`E2E_CHROME_BINARY` and `E2E_FIREFOX_BINARY` optionally pick browser binaries.
Each test creates and removes its own user and incidents, leaving existing data
alone. Reports go to `tests/e2e/target/surefire-reports` and final screenshots to
`tests/e2e/target/screenshots`.
