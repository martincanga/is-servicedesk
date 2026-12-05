# IS - Service Desk — Deployment Specification

| | |
|---|---|
| Version | 1.0.0 |
| Server | Ubuntu Server 26.04 LTS, static public IP |
| Public URL | `https://is-servicedesk.duckdns.org` |
| Reverse proxy | nginx (Ubuntu package) |
| TLS | Let's Encrypt via Certbot (snap) + `certbot-dns-duckdns`, DNS-01 challenge |
| App server | Gunicorn on `127.0.0.1:5000`, systemd service `servicedesk` |
| Database | PostgreSQL 18 (Ubuntu package), same machine |
| Front end | Built on the server (Node 24 from NodeSource, pnpm via corepack) |
| Backups | Nightly `pg_dump` at 03:00 via cron, 7 kept, local disk |
| Monitoring | Prometheus + exporters + Alertmanager (Ubuntu packages), Grafana (Grafana apt repo) |
| Alerts | Email via `relay.uniovi.es:25` to `uo301022@uniovi.es` |
| Deliverable | This document plus ready-to-copy files in `deploy/` |

Related specs: [`API_SPEC.md`](API_SPEC.md), [`FRONTEND_SPEC.md`](FRONTEND_SPEC.md).

## 1. Architecture

```
Internet ──► ufw (22, 80, 443)
               │
               ▼
             nginx :80  ── 301 ──► :443
             nginx :443 (TLS, is-servicedesk.duckdns.org)
               ├── /            → /srv/servicedesk/web/dist (static Astro build)
               ├── /api/        → Gunicorn 127.0.0.1:5000 → Flask app → PostgreSQL 127.0.0.1:5432
               └── /metrics     → denied
             nginx 127.0.0.1:8080/nginx_status (stub_status, for the exporter)

Localhost only (reach through SSH tunnel):
  Prometheus :9090   Alertmanager :9093   Grafana :3000
  node_exporter :9100   postgres_exporter :9187   nginx exporter :9113   blackbox_exporter :9115
```

## 2. DNS

- DuckDNS subdomain: `is-servicedesk` → `is-servicedesk.duckdns.org`.
- The server has a static IP. The DuckDNS A record is set once by hand in the DuckDNS dashboard; no updater runs.
- The DuckDNS **token** is used only by Certbot for the DNS challenge (§6).

## 3. Server layout

### 3.1 Accounts

| User | Kind | Purpose |
|---|---|---|
| `servicedesk` | system user, no login shell (`/usr/sbin/nologin`), home `/var/lib/servicedesk` | Owns the checkout, runs Gunicorn, builds the front end, runs the backup |
| admin user | regular sudo user | Runs install steps and `deploy.sh` over SSH |

### 3.2 Paths

| Path | Owner / mode | Content |
|---|---|---|
| `/srv/servicedesk/` | `servicedesk:servicedesk` | Git checkout of the repository |
| `/srv/servicedesk/.venv/` | `servicedesk` | Python 3.14 virtualenv |
| `/srv/servicedesk/.env` | `servicedesk:servicedesk 0600` | App and database secrets (§5.3) |
| `/srv/servicedesk/web/dist/` | `servicedesk`, world-readable | Built front end served by nginx |
| `/var/backups/servicedesk/` | `servicedesk:servicedesk 0700` | Database dumps |
| `/etc/letsencrypt/duckdns.ini` | `root:root 0600` | DuckDNS token for Certbot |
| `/run/servicedesk/` | created by systemd | Gunicorn's Prometheus multiprocess directory |

nginx (`www-data`) must be able to traverse `/srv/servicedesk` and `/srv/servicedesk/web` and read `web/dist`, but not read `.env`.

### 3.3 Packages

| Package | Source |
|---|---|
| `nginx`, `postgresql` (18), `python3-venv` (Python 3.14), `git`, `ufw`, `acl` | Ubuntu |
| `prometheus`, `prometheus-node-exporter`, `prometheus-postgres-exporter`, `prometheus-nginx-exporter`, `prometheus-blackbox-exporter`, `prometheus-alertmanager` | Ubuntu |
| `grafana` | `https://apt.grafana.com` (official Grafana apt repo) |
| `nodejs` 24.x | NodeSource apt repo (`web/.nvmrc` says 24; `web/package.json` allows 24 or 26) |
| pnpm | `corepack enable`; version pinned by `packageManager` in `web/package.json` |
| `certbot`, `certbot-dns-duckdns` | snap |

## 4. Firewall

```
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable
```

Every other service listens on `127.0.0.1` only (§9), so it is unreachable from outside even without ufw.

## 5. Application

### 5.1 Code
- Cloned with `git clone <git-remote-url> /srv/servicedesk` as `servicedesk`. The remote URL is filled in at install time.
- Python: `python3 -m venv /srv/servicedesk/.venv`, then `pip install -r requirements.txt`.
- Front end: `cd web && pnpm install --frozen-lockfile && pnpm build`, run as `servicedesk`.

### 5.2 Changes required in the repository

| Change | Detail |
|---|---|
| `requirements.txt` | Add `gunicorn` and `prometheus-flask-exporter` |
| App metrics | Expose `/metrics` on the Flask app with `prometheus-flask-exporter` in **multiprocess mode** (Gunicorn runs several workers), using `PROMETHEUS_MULTIPROC_DIR`. Metrics must include request count by method, endpoint and status, and a request-duration histogram (used by the 5xx and p95 alerts). Existing tests must keep passing. |
| `deploy/gunicorn.conf.py` | Gunicorn config: bind, worker count, and the `child_exit` hook that marks dead workers for the multiprocess collector |
| `web/deploy/nginx.conf` | Delete; replaced by `deploy/nginx/servicedesk.conf`. Update `README.md` where it refers to it |

### 5.3 Environment file (`/srv/servicedesk/.env`)

The app already loads `.env` from the repository root. On the server it contains:

| Variable | Value |
|---|---|
| `POSTGRES_DB` | `servicedesk` |
| `POSTGRES_USER` | `servicedesk_owner` |
| `POSTGRES_PASSWORD` | generated at install |
| `POSTGRES_PORT` | `5432` |
| `DATABASE_URL` | `postgresql+psycopg://servicedesk_app:<generated>@127.0.0.1:5432/servicedesk` |
| `JWT_SECRET_KEY` | generated at install (stable; changing it logs everyone out) |

`.env` is git-ignored, so `git pull` never touches it.

### 5.4 systemd service (`deploy/systemd/servicedesk.service`)

```ini
[Unit]
Description=IS - Service Desk API (Gunicorn)
After=network.target postgresql.service
Requires=postgresql.service

[Service]
User=servicedesk
Group=servicedesk
WorkingDirectory=/srv/servicedesk
RuntimeDirectory=servicedesk
Environment=PROMETHEUS_MULTIPROC_DIR=/run/servicedesk
ExecStart=/srv/servicedesk/.venv/bin/gunicorn -c /srv/servicedesk/deploy/gunicorn.conf.py "app.backend:create_app()"
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

`RuntimeDirectory` gives a fresh, empty metrics directory on every start, which multiprocess mode requires.

### 5.5 Gunicorn (`deploy/gunicorn.conf.py`)
- `bind = "127.0.0.1:5000"`
- `workers = 2 × CPU cores + 1`, computed from `multiprocessing.cpu_count()` when Gunicorn starts.
- Logs go to stdout/stderr and end up in the journal (`journalctl -u servicedesk`).

## 6. TLS certificate

```
snap install --classic certbot
ln -s /snap/bin/certbot /usr/bin/certbot
snap set certbot trust-plugin-with-root=ok
snap install certbot-dns-duckdns
snap connect certbot:plugin certbot-dns-duckdns
```

`/etc/letsencrypt/duckdns.ini` (`root:root 0600`):
```ini
dns_duckdns_token = <duckdns-token>
```

Issue:
```
certbot certonly \
  --authenticator dns-duckdns \
  --dns-duckdns-credentials /etc/letsencrypt/duckdns.ini \
  --dns-duckdns-propagation-seconds 60 \
  -d is-servicedesk.duckdns.org \
  -m uo301022@uniovi.es --agree-tos --no-eff-email
```

- Renewal: the Certbot snap's own systemd timer.
- After each renewal, `deploy/letsencrypt/reload-nginx.sh` (installed in `/etc/letsencrypt/renewal-hooks/deploy/`) runs `systemctl reload nginx`.
- Certificate files: `/etc/letsencrypt/live/is-servicedesk.duckdns.org/{fullchain,privkey}.pem`.

## 7. nginx (`deploy/nginx/servicedesk.conf`)

Installed as `/etc/nginx/sites-available/servicedesk`, linked into `sites-enabled`; the `default` site is removed.

```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=10r/m;

server {
    listen 80;
    listen [::]:80;
    server_name is-servicedesk.duckdns.org;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name is-servicedesk.duckdns.org;

    ssl_certificate     /etc/letsencrypt/live/is-servicedesk.duckdns.org/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/is-servicedesk.duckdns.org/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    root /srv/servicedesk/web/dist;
    index index.html;

    location = /api/auth/login {
        limit_req zone=login burst=10 nodelay;
        limit_req_status 429;
        include /etc/nginx/snippets/servicedesk-proxy.conf;
    }

    location /api/ {
        include /etc/nginx/snippets/servicedesk-proxy.conf;
    }

    location = /metrics {
        return 404;
    }

    location = / {
        return 302 /incidents;
    }

    location / {
        try_files $uri $uri/ =404;
    }
}

server {
    listen 127.0.0.1:8080;
    location = /nginx_status {
        stub_status;
    }
}
```

`deploy/nginx/servicedesk-proxy.conf` (installed in `/etc/nginx/snippets/`):
```nginx
proxy_pass http://127.0.0.1:5000;
proxy_set_header Host $host;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
```

## 8. Database

### 8.1 PostgreSQL
- PostgreSQL 18 from Ubuntu, listening on `localhost` only (package default).
- Clients connect over TCP to `127.0.0.1` with password authentication (`scram-sha-256`, package default for `host` lines).

### 8.2 Roles

| Role | Created by | Privileges | Used by |
|---|---|---|---|
| `servicedesk_owner` | install (as `postgres`) | `LOGIN`, `CREATEROLE` (to manage `servicedesk_app`), password, not superuser; owns database `servicedesk` | `python -m app.backend.db.setup`, backups, restores |
| `servicedesk_app` | `python -m app.backend.db.setup` | Data access to the three tables and their sequences only | The running app (`DATABASE_URL`) |
| `postgres_exporter` | install (as `postgres`) | `LOGIN`, password, member of `pg_monitor` | postgres_exporter |

### 8.3 Schema
Created by the backend's own command, run as `servicedesk` from `/srv/servicedesk`:
```
.venv/bin/python -m app.backend.db.setup
```
It creates missing tables, enums and indexes as `servicedesk_owner` and creates/updates `servicedesk_app` with its grants. It is safe to repeat. It does not migrate existing tables.

The first user is created with:
```
.venv/bin/flask --app app.backend create-user --name '<name>' --email '<email>'
```

## 9. Monitoring

All components are Ubuntu packages running as systemd services, except Grafana (Grafana apt repo). Each listens on `127.0.0.1` only.

| Component | Address | Config |
|---|---|---|
| Prometheus | `127.0.0.1:9090` | `/etc/prometheus/prometheus.yml`, rules in `/etc/prometheus/rules/servicedesk.yml`; retention 15 days |
| Alertmanager | `127.0.0.1:9093` | `/etc/prometheus/alertmanager.yml` |
| node_exporter | `127.0.0.1:9100` | systemd collector enabled; textfile collector reads `/var/lib/prometheus/node-exporter/` |
| postgres_exporter | `127.0.0.1:9187` | Connects as `postgres_exporter`; connection string in `/etc/default/prometheus-postgres-exporter` (`root:prometheus 0640`) |
| nginx exporter | `127.0.0.1:9113` | Scrapes `http://127.0.0.1:8080/nginx_status` |
| blackbox_exporter | `127.0.0.1:9115` | `/etc/prometheus/blackbox.yml` |
| Grafana | `127.0.0.1:3000` | `/etc/grafana/grafana.ini`, provisioning in `/etc/grafana/provisioning/` |

Listen addresses and flags are set through each package's `/etc/default/<package>` `ARGS`.

### 9.1 Scrape jobs (`deploy/prometheus/prometheus.yml`)

| Job | Target |
|---|---|
| `prometheus` | `127.0.0.1:9090` |
| `node` | `127.0.0.1:9100` |
| `postgres` | `127.0.0.1:9187` |
| `nginx` | `127.0.0.1:9113` |
| `servicedesk` | `127.0.0.1:5000/metrics` |
| `blackbox_web` | Probe `https://is-servicedesk.duckdns.org/` with module `http_2xx` (follows the redirect to `/incidents`, expects 2xx) |
| `blackbox_api` | Probe `https://is-servicedesk.duckdns.org/api/incidents` with module `http_401` (no token, expects 401: proves nginx → Gunicorn → Flask answer) |

The HTTPS probes also report `probe_ssl_earliest_cert_expiry`, shown in Grafana.

### 9.2 Backup metrics (textfile collector)
After every run, the backup script writes `/var/lib/prometheus/node-exporter/servicedesk_backup.prom` atomically (temp file + rename in the same directory):

```
servicedesk_backup_last_run_timestamp_seconds <unix time>
servicedesk_backup_last_exit_status <0 on success, non-zero on failure>
servicedesk_backup_last_success_timestamp_seconds <unix time of last success>
servicedesk_backup_last_size_bytes <size of last successful dump>
```

`servicedesk` gets write access to that directory.

### 9.3 Alert rules (`deploy/prometheus/rules/servicedesk.yml`)

| Alert | Condition | For |
|---|---|---|
| `NodeDown` | `up{job="node"} == 0` | 5m |
| `HighCpuUsage` | CPU busy > 90% | 15m |
| `HighMemoryUsage` | `1 - MemAvailable/MemTotal` > 95% | 10m |
| `DiskAlmostFull` | Any real filesystem > 90% used | 5m |
| `ServiceDown` | `probe_success == 0` for `blackbox_web` or `blackbox_api` | 2m |
| `HighErrorRate` | App 5xx responses > 5% of all responses | 5m |
| `SlowResponses` | App p95 request duration > 1s | 10m |
| `PostgresDown` | `pg_up == 0` | 2m |
| `SystemdUnitFailed` | `node_systemd_unit_state{state="failed"} == 1` for `servicedesk`, `nginx`, `postgresql@18-main`, `prometheus`, `prometheus-alertmanager`, `grafana-server` | 1m |
| `BackupFailed` | `servicedesk_backup_last_exit_status != 0` | 0m |
| `BackupMissing` | `time() - servicedesk_backup_last_success_timestamp_seconds > 26 * 3600` | 0m |

### 9.4 Alertmanager (`deploy/prometheus/alertmanager.yml`)

```yaml
global:
  smtp_smarthost: relay.uniovi.es:25
  smtp_from: noreply-is-servicedesk@uniovi.es
  smtp_require_tls: false

route:
  receiver: email
  group_by: [alertname]
  repeat_interval: 4h

receivers:
  - name: email
    email_configs:
      - to: uo301022@uniovi.es
        send_resolved: false
```

The relay needs no authentication and no TLS.

### 9.5 Grafana
- Installed from `https://apt.grafana.com`; `http_addr = 127.0.0.1`, `http_port = 3000`.
- Admin login: Grafana's default `admin` / `admin`, changed on first login.
- Provisioned data source: Prometheus at `http://127.0.0.1:9090`.
- Provisioned dashboards (JSON files committed in `deploy/grafana/dashboards/`):

| Dashboard | Source |
|---|---|
| Node Exporter Full | grafana.com ID 1860 |
| PostgreSQL Database | grafana.com ID 9628 |
| NGINX exporter | grafana.com ID 12708 |
| IS - Service Desk | Custom: request rate, 5xx rate, p95 latency, probe status, certificate expiry, last backup age and size |

### 9.6 Access through SSH

```
ssh -L 3000:127.0.0.1:3000 -L 9090:127.0.0.1:9090 -L 9093:127.0.0.1:9093 <admin>@is-servicedesk.duckdns.org
```
Then open `http://localhost:3000` (Grafana), `:9090` (Prometheus), `:9093` (Alertmanager).

## 10. Backups

### 10.1 Schedule
`deploy/cron/servicedesk-backup`, installed as `/etc/cron.d/servicedesk-backup`:
```
0 3 * * * servicedesk /srv/servicedesk/deploy/backup/backup.sh
```
03:00 server time, every day.

### 10.2 Script (`deploy/backup/backup.sh`)
1. Read `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` from `/srv/servicedesk/.env`.
2. `pg_dump -Fc -h 127.0.0.1 -U servicedesk_owner servicedesk` into a temporary file in `/var/backups/servicedesk/`, then rename it to `servicedesk-YYYYMMDD-HHMMSS.dump` once complete.
3. Only after a successful dump, delete all but the newest **7** dumps.
4. Write the metrics in §9.2, success or failure.
5. Exit non-zero on failure.

Dumps use pg_dump's custom format (compressed). They are not encrypted. Only `servicedesk` can read the directory.

### 10.3 Restore runbook

Run on the server as the admin user.

1. Choose the dump: `ls -l /var/backups/servicedesk/`.
2. Stop the app: `sudo systemctl stop servicedesk`.
3. Recreate the database:
   ```
   sudo -u postgres dropdb servicedesk
   sudo -u postgres createdb -O servicedesk_owner servicedesk
   ```
4. Restore as the owner:
   ```
   sudo -u servicedesk sh -c 'set -a; . /srv/servicedesk/.env; \
     PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -h 127.0.0.1 -U "$POSTGRES_USER" \
     -d "$POSTGRES_DB" --exit-on-error /var/backups/servicedesk/<file>.dump'
   ```
5. Re-apply the runtime role's grants: `sudo -u servicedesk sh -c 'cd /srv/servicedesk && .venv/bin/python -m app.backend.db.setup'`.
6. Start the app: `sudo systemctl start servicedesk`.
7. Check: log in on the website, open the incident list and an incident with comments.

## 11. Updates (`deploy/deploy.sh`)

Run by the admin user: `sudo /srv/servicedesk/deploy/deploy.sh`. Steps, stopping on the first error:

1. As `servicedesk`: `git -C /srv/servicedesk pull --ff-only`.
2. As `servicedesk`: `.venv/bin/pip install -r requirements.txt`.
3. As `servicedesk`: `.venv/bin/python -m app.backend.db.setup` (idempotent; creates anything new).
4. As `servicedesk`: `cd web && pnpm install --frozen-lockfile && pnpm build`.
5. `systemctl restart servicedesk`.
6. `nginx -t && systemctl reload nginx` (in case `deploy/nginx` changed; copying changed config into `/etc` stays manual).

## 12. First install, in order

1. Point the DuckDNS record at the server's IP.
2. Install packages (§3.3) and configure ufw (§4).
3. Create the `servicedesk` user and paths (§3).
4. PostgreSQL: create `servicedesk_owner`, database `servicedesk`, `postgres_exporter` (§8.2).
5. Clone the repo, write `.env`, create the venv, run setup, create the first user (§5, §8.3).
6. Build the front end (§5.1).
7. Install and start `servicedesk.service` (§5.4).
8. Obtain the certificate (§6), install the nginx config, reload (§7).
9. Install and configure Prometheus, exporters, Alertmanager and Grafana (§9).
10. Install the backup cron job and run the script once by hand (§10).
11. Verify: site loads over HTTPS, HTTP redirects, all Prometheus targets are `UP`, a test alert email arrives, a backup file exists.

## 13. `deploy/` directory

```
deploy/
├── deploy.sh
├── gunicorn.conf.py
├── systemd/servicedesk.service
├── nginx/servicedesk.conf
├── nginx/servicedesk-proxy.conf
├── letsencrypt/reload-nginx.sh
├── backup/backup.sh
├── cron/servicedesk-backup
├── prometheus/prometheus.yml
├── prometheus/rules/servicedesk.yml
├── prometheus/alertmanager.yml
├── prometheus/blackbox.yml
├── defaults/                       # /etc/default/* ARGS for each exporter, Prometheus, Alertmanager
└── grafana/
    ├── provisioning/datasources/prometheus.yml
    ├── provisioning/dashboards/servicedesk.yml
    └── dashboards/{node-exporter-full,postgresql,nginx,servicedesk}.json
```

Secrets (`.env`, `duckdns.ini`, the postgres_exporter connection string) are never committed. `deploy/` holds templates with `<placeholders>` for them.
