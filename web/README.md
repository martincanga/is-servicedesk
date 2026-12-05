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

## Implementation notes

- Already logged-in visitors to `/login` go to `/incidents`, as requested.
- Shared refresh promises and token comparison cover concurrent and delayed 401s.
- Native forms use custom inline validation for the exact specified messages.
- API-provided content is inserted as text, and descriptions/comments preserve whitespace.
- Accessible labels, focus styles, native dialog focus management, semantic tables,
  and a responsive layout are included without a UI framework.
