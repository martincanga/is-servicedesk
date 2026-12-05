# IS - Service Desk — Front End Specification

| | |
|---|---|
| Version | 1.0.0 |
| Framework | Astro (latest stable at setup time), static output |
| Language | TypeScript |
| Interactivity | Plain TypeScript in Astro `<script>` tags (no UI framework) |
| Styling | Tailwind CSS (latest stable at setup time) |
| Package manager | pnpm |
| Runtime | Node.js LTS |
| UI language | English |
| Location | `web/` |
| Backend contract | [`API_SPEC.md`](API_SPEC.md), [`openapi.yaml`](openapi.yaml) |
| End-to-end tests | Selenium, Java 21, Maven, JUnit 5, in `web/e2e/` |

## 1. Architecture

- Astro builds **static pages** (`output: "static"`). All data is loaded in the browser by calling the Flask API with `fetch`.
- The front end and the API are served from the **same origin**, so no CORS is needed:
  - **Development:** the Astro dev server proxies `/api` to Flask (`vite.server.proxy` in `astro.config.mjs`, target `http://localhost:5000`).
  - **Production:** a reverse proxy serves the built files from `web/dist/` and forwards `/api` to Flask.
- All API calls use relative URLs (`/api/...`).

## 2. Pages and routes

| Route | File | Access | Purpose |
|---|---|---|---|
| `/` | redirect | — | Redirects to `/incidents` (Astro `redirects` config) |
| `/login` | `src/pages/login.astro` | public | Log in |
| `/incidents?page=N` | `src/pages/incidents/index.astro` | logged in | Paginated incident list |
| `/incidents/detail?id=N` | `src/pages/incidents/detail.astro` | logged in | One incident, its comments, add comment, delete |
| `/incidents/edit` | `src/pages/incidents/edit.astro` | logged in | Create a new incident |
| `/incidents/edit?id=N` | `src/pages/incidents/edit.astro` | logged in | Edit an existing incident |

Incident ids and the list page number travel in the **query string**, because a static build cannot generate one page per id.

## 3. Layout

`src/layouts/Layout.astro` wraps every page.

- Page `<title>`: `<Page name> · IS - Service Desk` (e.g. `Incidents · IS - Service Desk`).
- Header (on every logged-in page):
  - **IS - Service Desk** (app name, links to `/incidents`)
  - **Incidents** link → `/incidents`
  - **New incident** link → `/incidents/edit`
  - **Logout** button → clears the tokens and goes to `/login`

## 4. Authentication

### 4.1 Token storage
`src/lib/auth.ts` stores both tokens in `localStorage`:

| Key | Value |
|---|---|
| `access_token` | Access token (1 hour) |
| `refresh_token` | Refresh token (30 days) |

### 4.2 Login page (`/login`)
- Form fields: **Email** (`type="email"`, required) and **Password** (`type="password"`, required).
- On submit: `POST /api/auth/login`. On `200`, store both tokens and go to the `next` query parameter if present, otherwise to `/incidents`.
- On `401`, show the API's `message` in an error banner above the form. The password field is cleared; the email is kept.
- `next` is only followed if it is a relative path starting with a single `/` (e.g. `/incidents/detail?id=4`). Anything else is ignored and the user goes to `/incidents`, so the login page cannot be used to redirect to another site.

### 4.3 Protecting pages
Every page except `/login` checks for an access token on load before fetching anything. If there is none, it redirects to `/login?next=<current path + query, URL-encoded>`.

### 4.4 Expired tokens
`src/lib/api.ts` is the only module that calls `fetch`. It adds `Authorization: Bearer <access_token>` to every request and handles `401` responses:

1. On a `401` from any endpoint except `/api/auth/login` and `/api/auth/refresh`, call `POST /api/auth/refresh` with the refresh token.
2. If refresh succeeds, store the new access token and retry the original request **once**.
3. If refresh fails, or the retried request is `401` again, clear both tokens and redirect to `/login?next=<current page>`.
4. If several requests get a `401` at the same time, they share one refresh call rather than each starting their own.

### 4.5 Logout
Removes both tokens from `localStorage` and goes to `/login`. No API call is needed.

## 5. Pages in detail

### 5.1 Incident list (`/incidents?page=N`)
- Reads `page` from the query string (missing or invalid → `1`) and calls `GET /api/incidents?page=N&per_page=10`.
- `per_page` is always 10; the user cannot change it.
- Table columns:

| Column | Content |
|---|---|
| Title | Incident title, linked to `/incidents/detail?id=<id>` |
| Priority | Priority badge (§6) |
| Status | Status badge (§6) |
| Created | `created_at` (§7) |
| Updated | `updated_at` (§7) |

- **Pagination** below the table: **Previous**, numbered page links `1 2 3 …`, **Next**.
  - Previous is disabled on page 1; Next is disabled on the last page.
  - The current page is highlighted and not a link.
  - Every page link points to `/incidents?page=<n>`, so the browser's Back button and shared links keep the page.
  - Hidden when `pages` ≤ 1.
- States:
  - While loading: `Loading…`
  - `total` is 0: `No incidents yet.` with a link to **New incident**
  - A page past the last one (`items` empty but `total` > 0): `This page is empty.` with a link to page 1

### 5.2 Incident detail (`/incidents/detail?id=N`)
- Calls `GET /api/incidents/{id}` and `GET /api/incidents/{id}/comments`.
- Shows: title, priority badge, status badge, description (whitespace and line breaks preserved), created and updated dates.
- The status badge is a button (badge followed by `▾`). Clicking it opens a menu listing every status as a badge, with a check mark on the current one.
  - Picking a different status saves it immediately with `PUT /api/incidents/{id}`, resending the title, description and priority as loaded. The badge is disabled while saving and only changes on success; errors show in the page's error banner. On success the **Updated** date is refreshed.
  - Keyboard: ↓/↑ on the badge opens the menu; ↓/↑, Home and End move between statuses; Enter or Space picks; Escape closes without saving. Clicking outside also closes it.
- Actions:
  - **Edit** → `/incidents/edit?id=<id>`
  - **Delete** → opens a confirmation dialog (§5.4)
- **Comments** section, oldest first. Each comment shows:
  - Author: `user_name`, or `Deleted user` when it is `null`
  - Date: `created_at` (§7)
  - Text: `comment`, with whitespace and line breaks preserved
- **Add comment** form below the comments: one textarea and a **Post comment** button.
  - On success (`201`), the returned comment is appended to the end of the list and the textarea is cleared.
- States:
  - While loading: `Loading…`
  - No comments: `No comments yet.`
  - Missing `id`, or the API returns `404`: `Incident not found.` with a link back to `/incidents`

### 5.3 Create / edit form (`/incidents/edit`, `/incidents/edit?id=N`)
One page handles both modes. Without `id` it creates; with `id` it loads the incident and edits it.

| Field | Control | Create | Edit |
|---|---|---|---|
| Title | text input | required | required, prefilled |
| Description | textarea | required | required, prefilled |
| Priority | select: Low, Medium, High | required, **no preselected value** | required, prefilled |
| Status | select: Open, In progress, Closed | not shown (the server sets `open`) | required, prefilled |

- Heading and button: **New incident** / **Create incident** in create mode; **Edit incident** / **Save changes** in edit mode.
- Create sends `POST /api/incidents` with `title`, `description` and `priority`.
- Edit sends `PUT /api/incidents/{id}` with `title`, `description`, `priority` and `status`.
- On success, go to `/incidents/detail?id=<id>` for the created or edited incident.
- A **Cancel** link returns to the detail page (edit) or the list (create).
- In edit mode, a missing incident (`404`) shows `Incident not found.` with a link back to `/incidents`.

### 5.4 Delete confirmation
- Only on the detail page.
- An in-page modal dialog (an HTML `<dialog>` element, not the browser's `confirm()`):
  - Text: `Delete "<title>"? Its comments will be deleted too. This can't be undone.`
  - Buttons: **Cancel** and **Delete**
- **Delete** sends `DELETE /api/incidents/{id}`. On `204`, go to `/incidents`.

## 6. Badges

Coloured pills with human-readable labels.

| Field | Value | Label | Colour |
|---|---|---|---|
| Priority | `high` | High | red |
| Priority | `medium` | Medium | amber |
| Priority | `low` | Low | grey |
| Status | `open` | Open | blue |
| Status | `in_progress` | In progress | amber |
| Status | `closed` | Closed | green |

The value → label mapping lives in one module (`src/lib/labels.ts`) and is reused by the badges and the form selects.

## 7. Dates

Dates from the API (ISO 8601, UTC) are shown in the user's timezone and browser locale, with date and time, using `Intl.DateTimeFormat(undefined, { dateStyle: "short", timeStyle: "short" })`. Example in `en-US`: `12/5/26, 9:20 AM`.

## 8. Validation and errors

### 8.1 Client-side validation
Checked in the browser before sending. The message is shown under the field and the request is not sent.

| Form | Field | Rule | Message |
|---|---|---|---|
| Login | Email | required | `Enter your email.` |
| Login | Password | required | `Enter your password.` |
| Incident | Title | required | `Enter a title.` |
| Incident | Description | required | `Enter a description.` |
| Incident | Priority | required | `Choose a priority.` |
| Incident (edit) | Status | required | `Choose a status.` |
| Comment | Comment | required | `Write a comment.` |

### 8.2 API errors
Other rules are left to the API: a malformed email gets the login 401, and a title over 255 characters gets a 400. Any non-2xx response that isn't handled above (401 handling in §4.4, 404 pages in §5) shows the API's `message` in an error banner above the form or page content. If the request fails without a response (network error), the banner says `Couldn't reach the server. Check your connection and try again.`

## 9. Project structure (`web/`)

```
web/
├── astro.config.mjs        # static output, /api dev proxy, / → /incidents redirect
├── package.json
├── tsconfig.json
├── src/
│   ├── layouts/
│   │   └── Layout.astro
│   ├── components/
│   │   └── Header.astro
│   ├── lib/
│   │   ├── api.ts          # fetch wrapper: auth header, 401 → refresh → retry
│   │   ├── auth.ts         # token storage, login redirect, logout
│   │   ├── types.ts        # Incident, IncidentPage, Comment, Error (match openapi.yaml)
│   │   ├── labels.ts       # value → label / colour for priority and status
│   │   ├── ui.ts           # DOM helpers: badges, dates, comments
│   │   └── validation.ts   # client-side form rules
│   ├── pages/
│   │   ├── login.astro
│   │   └── incidents/
│   │       ├── index.astro
│   │       ├── detail.astro
│   │       └── edit.astro
│   └── styles/
│       └── global.css      # Tailwind entry
└── e2e/                    # Selenium tests (§10)
```

### TypeScript types (`src/lib/types.ts`)

```ts
export type Priority = "low" | "medium" | "high";
export type Status = "open" | "in_progress" | "closed";

export interface Incident {
  id: number;
  title: string;
  description: string;
  priority: Priority;
  status: Status;
  created_at: string;
  updated_at: string;
}

export interface IncidentPage {
  items: Incident[];
  page: number;
  per_page: number;
  total: number;
  pages: number;
}

export interface Comment {
  id: number;
  incident_id: number;
  user_id: number | null;
  user_name: string | null;
  comment: string;
  created_at: string;
}

export interface ApiError {
  error: "bad_request" | "unauthorized" | "not_found" | "internal_error";
  message: string;
}
```

## 10. End-to-end tests (Selenium)

| | |
|---|---|
| Location | `web/e2e/` (its own Maven project) |
| Language | Java 21 |
| Build | Maven |
| Framework | JUnit 5 |
| Browsers | Chrome and Firefox: every test runs in both |
| Mode | Visible browser (not headless) |
| Target | The running front end, using the running Flask API |
| Database | The development database, connecting with the same database user as the application |

### 10.1 Test data
- Before the tests, the suite inserts a test user directly into the `users` table through JDBC. The stored `password_hash` must be in a format Werkzeug's `check_password_hash` accepts, for example `pbkdf2:sha256:<iterations>$<salt>$<hex digest>` computed with Java's `PBKDF2WithHmacSHA256`.
- After the tests, the suite deletes **everything it created**: the incidents and comments it created, then the test user.
- Configuration comes from environment variables: the front end's base URL and the database connection (JDBC URL, user, password).

### 10.2 Flows to cover

| Area | Scenarios |
|---|---|
| Auth | Login with correct credentials; login with wrong credentials shows the error; opening a protected page while logged out redirects to login and back to that page after logging in; logout clears the session and returns to login |
| Incident CRUD | Create an incident and land on its detail page; view it; edit it (including status) and see the changes; delete it via the confirmation dialog and land on the list; cancelling the dialog keeps the incident |
| Comments | Add a comment; it appears at the end of the list with the test user's name and the textarea is cleared |
| List & validation | Pagination with more than 10 incidents: numbered links, Previous/Next state, page number kept in the URL and restored by Back; client-side validation messages appear and block submission for each rule in §8.1 |

## 11. Backend change required

The front end shows comment authors by name, so the API's `Comment` response now includes `user_name` (string, `null` if the user was deleted). This is already reflected in `API_SPEC.md` and `openapi.yaml`.
