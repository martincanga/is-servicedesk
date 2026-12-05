# Service Desk front end

Static Astro pages, TypeScript, Tailwind CSS and plain browser scripts. All API
requests use relative `/api/...` URLs. The backend must include `user_name` in
comment responses; the Flask implementation in this repository does.

## Development

Use Node.js 24 LTS (see `.nvmrc`) and pnpm (`npm install -g pnpm@12.26.0` if needed). From the repository root:

```sh
docker compose up -d --wait postgres
.venv/bin/flask --app app.backend run --host 127.0.0.1 --port 5000
```

In another terminal:

```sh
cd web
pnpm install
pnpm dev
```

Open <http://127.0.0.1:4321>. Astro proxies `/api` to `http://localhost:5000`.
The root `.env` is read by Flask only; database credentials and the JWT signing
secret are never included in the static front end. Create a login if needed:

```sh
.venv/bin/flask --app app.backend create-user --name Ana --email ana@example.com
```

## Build and production

```sh
cd web
pnpm build
```

This runs TypeScript/Astro checks and generates `web/dist`. TypeScript 6 is used
because the installed Astro checker does not yet support TypeScript 7.
`pnpm preview` previews static files only; use Nginx for a working production
API proxy. Adapt `deploy/nginx.conf` with your document root and hostname, and
run Flask through your production WSGI server on port 5000. Configure TLS in
your deployment. The example preserves `/api` when proxying and serves Astro's
static directory pages. No SPA fallback or CORS is required.

## Visible Selenium tests

Requirements: Java 21, Maven, a graphical desktop session, Chrome and Firefox,
and the running development stack above. Selenium Manager resolves drivers and
can download Chrome for Testing when Chrome is absent. Browsers are always
visible; the suite never enables headless mode.

The Maven suite reads only environment configuration:

```sh
export JAVA_HOME=/path/to/jdk-21
export E2E_BASE_URL=http://127.0.0.1:4321
export E2E_JDBC_URL=jdbc:postgresql://127.0.0.1:5432/servicedesk
export E2E_DB_USER=servicedesk_app
export E2E_DB_PASSWORD='<the application database password>'
cd web/e2e
mvn test
```

Optional `E2E_CHROME_BINARY` and `E2E_FIREFOX_BINARY` select browser binaries.
To read the existing root `.env` without copying its credentials into commands,
run this equivalent convenience launcher from the repository root:

```sh
export JAVA_HOME=/path/to/jdk-21
.venv/bin/python web/e2e/run-local.py
```

Each JUnit parameterized test runs in Chrome and Firefox. The suite inserts a
unique test user over JDBC with a Werkzeug-compatible PBKDF2 hash using the
application database role. It uses unique incident titles and deletes its
comments, incidents, and users in `@AfterEach`, including after assertion
failures. Existing application records are preserved. Run against the development
database; do not interrupt the process if you want its cleanup hooks to finish.

Tests cover login/logout and return paths, CRUD and cancel/delete dialogs,
comments and authors, pagination and Back, every specified validation rule,
refresh and session expiry, missing incidents, and network/API error banners.
Network and server-error UI cases inject responses in the browser; all business
flows use the real API and PostgreSQL. Reports are in `e2e/target/surefire-reports`
and final screenshots in `e2e/target/screenshots` (both ignored by Git).

## Implementation notes

- Already logged-in visitors to `/login` go to `/incidents`, as requested.
- Shared refresh promises and token comparison cover concurrent and delayed 401s.
- Native forms use custom inline validation for the exact specified messages.
- API-provided content is inserted as text, and descriptions/comments preserve whitespace.
- Accessible labels, focus styles, native dialog focus management, semantic tables,
  and a responsive layout are included without a UI framework.
