# Installing IS - Service Desk on a server

This guide takes a fresh **Ubuntu Server 26.04 LTS** machine to a working,
monitored and backed-up deployment at `https://is-servicedesk.duckdns.org`.
[`docs/DEPLOYMENT_SPEC.md`](../docs/DEPLOYMENT_SPEC.md) is the design behind it;
section numbers (§) refer to it.

Run everything as your normal sudo user over SSH. Commands are meant to be
pasted one block at a time. `<placeholders>` are the only things you fill in.

## Before you start: known limitations

These were accepted in the design. Keep them in mind:

- **Monitoring runs on the server it watches.** If the whole machine goes down
  (power, kernel panic, network), Prometheus and Alertmanager go down with it
  and **no email is sent**. Alerts only cover problems the server survives.
- **Backups live only on the server's own disk** (`/var/backups/servicedesk`).
  Losing the disk loses the database *and* its backups. Copy a dump elsewhere
  by hand if you need an off-machine copy.
- **A rate-limited login gets nginx's own HTML page.** After about 10 quick
  login attempts from one address, nginx answers `429` with an HTML body, not
  the API's JSON `{"error": ..., "message": ...}` format.

## What goes where

| Repository file | Installed as |
|---|---|
| `deploy/systemd/servicedesk.service` | `/etc/systemd/system/servicedesk.service` |
| `deploy/gunicorn.conf.py` | used in place from the checkout |
| `deploy/nginx/servicedesk.conf` | `/etc/nginx/sites-available/servicedesk` (+ link in `sites-enabled`) |
| `deploy/nginx/servicedesk-proxy.conf` | `/etc/nginx/snippets/servicedesk-proxy.conf` |
| `deploy/letsencrypt/reload-nginx.sh` | `/etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh` |
| `deploy/backup/backup.sh` | used in place from the checkout |
| `deploy/cron/servicedesk-backup` | `/etc/cron.d/servicedesk-backup` |
| `deploy/prometheus/prometheus.yml` | `/etc/prometheus/prometheus.yml` |
| `deploy/prometheus/rules/servicedesk.yml` | `/etc/prometheus/rules/servicedesk.yml` |
| `deploy/prometheus/alertmanager.yml` | `/etc/prometheus/alertmanager.yml` |
| `deploy/prometheus/blackbox.yml` | `/etc/prometheus/blackbox.yml` |
| `deploy/defaults/<package>` | `/etc/default/<package>` |
| `deploy/grafana/provisioning/datasources/prometheus.yml` | `/etc/grafana/provisioning/datasources/prometheus.yml` |
| `deploy/grafana/provisioning/dashboards/servicedesk.yml` | `/etc/grafana/provisioning/dashboards/servicedesk.yml` |
| `deploy/grafana/dashboards/*.json` | `/var/lib/grafana/dashboards/` |
| `deploy/deploy.sh` | run in place for updates |

Secrets never go into git: `.env`, the DuckDNS token and the postgres_exporter
password are created on the server in the steps below.

## 1. DNS (§2)

In the DuckDNS dashboard, set the `is-servicedesk` record to the server's
public IPv4 address. Nothing updates it afterwards. Check it from the server:

```sh
getent hosts is-servicedesk.duckdns.org
```

Keep the DuckDNS **token** (top of the DuckDNS page) at hand for step 8.

## 2. Firewall and packages (§3.3, §4)

Turn on the firewall first, so nothing installed below is reachable from
outside before it is configured. Allow SSH before enabling, or you lock
yourself out.

```sh
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

Ubuntu packages:

```sh
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y nginx postgresql python3-venv git ufw acl curl gnupg \
  prometheus prometheus-node-exporter prometheus-postgres-exporter \
  prometheus-nginx-exporter prometheus-blackbox-exporter prometheus-alertmanager
```

Node.js 24 (NodeSource) and Grafana (Grafana's apt repository):

```sh
sudo install -d -m 0755 /etc/apt/keyrings
curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
  | sudo gpg --dearmor -o /etc/apt/keyrings/nodesource.gpg
echo "deb [signed-by=/etc/apt/keyrings/nodesource.gpg] https://deb.nodesource.com/node_24.x nodistro main" \
  | sudo tee /etc/apt/sources.list.d/nodesource.list
curl -fsSL https://apt.grafana.com/gpg.key \
  | sudo gpg --dearmor -o /etc/apt/keyrings/grafana.gpg
echo "deb [signed-by=/etc/apt/keyrings/grafana.gpg] https://apt.grafana.com stable main" \
  | sudo tee /etc/apt/sources.list.d/grafana.list
sudo apt update
sudo apt install -y nodejs grafana
sudo corepack enable
```

`corepack` provides `pnpm`, at the version pinned in `web/package.json`.

Certbot and the DuckDNS plugin (snap):

```sh
sudo snap install --classic certbot
sudo ln -s /snap/bin/certbot /usr/bin/certbot
sudo snap set certbot trust-plugin-with-root=ok
sudo snap install certbot-dns-duckdns
sudo snap connect certbot:plugin certbot-dns-duckdns
```

Check the versions: Node 24, PostgreSQL 18, Python 3.14, nginx 1.28 or newer.

```sh
node --version; psql --version; python3 --version; nginx -v
```

## 3. App user and directories (§3.1, §3.2)

```sh
sudo useradd --system --user-group --home-dir /var/lib/servicedesk --create-home \
  --shell /usr/sbin/nologin servicedesk
sudo install -d -o servicedesk -g servicedesk -m 0755 /srv/servicedesk
sudo install -d -o servicedesk -g servicedesk -m 0700 /var/backups/servicedesk
# Let the backup script write its metrics for node_exporter's textfile collector.
sudo setfacl -m u:servicedesk:rwx /var/lib/prometheus/node-exporter
```

`/srv/servicedesk` is world-readable so nginx (`www-data`) can serve
`web/dist`. `.env` is created with mode `0600` in step 5, so only `servicedesk`
can read it.

## 4. PostgreSQL roles and database (§8.2)

**Do steps 4 and 5 in the same terminal**: the passwords generated here are
written into `.env` in step 5.

```sh
OWNER_PASSWORD=$(openssl rand -hex 32)
APP_PASSWORD=$(openssl rand -hex 32)
sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
CREATE ROLE servicedesk_owner LOGIN CREATEROLE PASSWORD '$OWNER_PASSWORD';
CREATE DATABASE servicedesk OWNER servicedesk_owner;
CREATE ROLE postgres_exporter LOGIN IN ROLE pg_monitor;
SQL
```

- `servicedesk_owner` owns the database and is **not** a superuser. It has
  `CREATEROLE` so that the setup command can create and update the app's own
  role `servicedesk_app`. It can only manage roles it created itself.
- `postgres_exporter` gets its password in step 9, next to the file that uses it.

If you lose the terminal before step 5, set a new password and carry on:
`OWNER_PASSWORD=$(openssl rand -hex 32); APP_PASSWORD=$(openssl rand -hex 32); sudo -u postgres psql -c "ALTER ROLE servicedesk_owner PASSWORD '$OWNER_PASSWORD'"`.

## 5. Code, `.env`, Python, schema, first user (§5, §8.3)

```sh
cd /
sudo -u servicedesk git clone <git-remote-url> /srv/servicedesk
```

Write `.env`. The secrets are generated here and never shown:

```sh
sudo -u servicedesk sh -c 'umask 077 && cat > /srv/servicedesk/.env' <<EOF
POSTGRES_DB=servicedesk
POSTGRES_USER=servicedesk_owner
POSTGRES_PASSWORD=$OWNER_PASSWORD
POSTGRES_PORT=5432
DATABASE_URL=postgresql+psycopg://servicedesk_app:$APP_PASSWORD@127.0.0.1:5432/servicedesk
JWT_SECRET_KEY=$(openssl rand -hex 32)
EOF
unset OWNER_PASSWORD APP_PASSWORD
ls -l /srv/servicedesk/.env    # -rw------- servicedesk servicedesk
```

`JWT_SECRET_KEY` must stay the same from now on: changing it logs everyone out.

Virtualenv, dependencies and the schema:

```sh
cd /srv/servicedesk
sudo -u servicedesk python3 -m venv .venv
sudo -u servicedesk .venv/bin/pip install -r requirements.txt
sudo -u servicedesk .venv/bin/python -m app.backend.db.setup
```

The last command prints `Schema ready; runtime role servicedesk_app has
application data access.` Create the first user (it asks for the password):

```sh
sudo -u servicedesk .venv/bin/flask --app app.backend create-user --name '<name>' --email '<email>'
```

## 6. Front end (§5.1)

```sh
cd /srv/servicedesk/web
sudo -u servicedesk env COREPACK_ENABLE_DOWNLOAD_PROMPT=0 pnpm install --frozen-lockfile
sudo -u servicedesk env COREPACK_ENABLE_DOWNLOAD_PROMPT=0 pnpm build
ls /srv/servicedesk/web/dist    # incidents/ login/ index.html _astro/
```

## 7. API service (§5.4)

```sh
sudo install -m 0644 /srv/servicedesk/deploy/systemd/servicedesk.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now servicedesk
systemctl status servicedesk --no-pager
curl -s http://127.0.0.1:5000/api/incidents    # {"error":"unauthorized",...}
```

Gunicorn starts 2 × CPU cores + 1 workers. Logs: `journalctl -u servicedesk`.

## 8. TLS certificate and nginx (§6, §7)

Store the DuckDNS token. It is typed at a hidden prompt, so it stays out of
your shell history:

```sh
sudo install -d -m 0755 /etc/letsencrypt
sudo install -m 0600 /dev/null /etc/letsencrypt/duckdns.ini
read -rsp 'DuckDNS token: ' DUCKDNS_TOKEN; echo
printf 'dns_duckdns_token = %s\n' "$DUCKDNS_TOKEN" | sudo tee /etc/letsencrypt/duckdns.ini >/dev/null
unset DUCKDNS_TOKEN
sudo ls -l /etc/letsencrypt/duckdns.ini    # -rw------- root root
```

Get the certificate (takes about a minute while DNS propagates):

```sh
sudo certbot certonly \
  --authenticator dns-duckdns \
  --dns-duckdns-credentials /etc/letsencrypt/duckdns.ini \
  --dns-duckdns-propagation-seconds 60 \
  -d is-servicedesk.duckdns.org \
  -m uo301022@uniovi.es --agree-tos --no-eff-email
```

Install the reload hook, the site and its proxy snippet, and drop the default site:

```sh
cd /srv/servicedesk
sudo install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
sudo install -m 0755 deploy/letsencrypt/reload-nginx.sh /etc/letsencrypt/renewal-hooks/deploy/
sudo install -m 0644 deploy/nginx/servicedesk-proxy.conf /etc/nginx/snippets/servicedesk-proxy.conf
sudo install -m 0644 deploy/nginx/servicedesk.conf /etc/nginx/sites-available/servicedesk
sudo ln -sf /etc/nginx/sites-available/servicedesk /etc/nginx/sites-enabled/servicedesk
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

Check that renewal works. A dry run does not run deploy hooks, so run the
hook once by hand too:

```sh
sudo certbot renew --dry-run
sudo /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
systemctl list-timers | grep certbot
```

## 9. Monitoring (§9)

Listen addresses and flags for every package. All of them listen on
`127.0.0.1` only:

```sh
cd /srv/servicedesk
for name in prometheus prometheus-alertmanager prometheus-node-exporter \
            prometheus-nginx-exporter prometheus-blackbox-exporter; do
  sudo install -m 0644 deploy/defaults/$name /etc/default/$name
done
```

postgres_exporter: set its database password and write it into its
`/etc/default` file (`root:prometheus 0640`):

```sh
EXPORTER_PASSWORD=$(openssl rand -hex 32)
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "ALTER ROLE postgres_exporter PASSWORD '$EXPORTER_PASSWORD'"
sudo install -m 0640 -o root -g prometheus deploy/defaults/prometheus-postgres-exporter /etc/default/
sudo sed -i "s/<postgres-exporter-password>/$EXPORTER_PASSWORD/" /etc/default/prometheus-postgres-exporter
unset EXPORTER_PASSWORD
```

Prometheus, alert rules, Alertmanager and blackbox configuration:

```sh
sudo install -m 0644 deploy/prometheus/prometheus.yml /etc/prometheus/prometheus.yml
sudo install -d -m 0755 /etc/prometheus/rules
sudo install -m 0644 deploy/prometheus/rules/servicedesk.yml /etc/prometheus/rules/
sudo install -m 0644 deploy/prometheus/alertmanager.yml /etc/prometheus/alertmanager.yml
sudo install -m 0644 deploy/prometheus/blackbox.yml /etc/prometheus/blackbox.yml
promtool check config /etc/prometheus/prometheus.yml
amtool check-config /etc/prometheus/alertmanager.yml
sudo systemctl restart prometheus prometheus-alertmanager prometheus-node-exporter \
  prometheus-postgres-exporter prometheus-nginx-exporter prometheus-blackbox-exporter
```

Grafana: listen on localhost only, provision the Prometheus data source and
the four dashboards, then start it:

```sh
sudo sed -i -e 's/^;\?http_addr =.*/http_addr = 127.0.0.1/' \
            -e 's/^;\?http_port =.*/http_port = 3000/' /etc/grafana/grafana.ini
grep -E '^http_(addr|port) =' /etc/grafana/grafana.ini
sudo install -m 0640 -o root -g grafana deploy/grafana/provisioning/datasources/prometheus.yml \
  /etc/grafana/provisioning/datasources/
sudo install -m 0640 -o root -g grafana deploy/grafana/provisioning/dashboards/servicedesk.yml \
  /etc/grafana/provisioning/dashboards/
sudo install -d -m 0755 /var/lib/grafana/dashboards
sudo install -m 0644 deploy/grafana/dashboards/*.json /var/lib/grafana/dashboards/
sudo systemctl enable --now grafana-server
```

Check that only nginx and SSH listen publicly:

```sh
sudo ss -ltnp | awk 'NR > 1 { print $4, $6 }' | sort
```

Expected: `0.0.0.0:80`, `0.0.0.0:443` (and `[::]` twins) for nginx,
`0.0.0.0:22` for SSH, and `127.0.0.1:` for 3000, 5000, 5432, 8080,
9090, 9093, 9100, 9113, 9115 and 9187. Alertmanager has no `:9094`: its
clustering is turned off.

To reach Prometheus, Alertmanager and Grafana from your own computer, open an
SSH tunnel (§9.6) and browse `http://localhost:3000` (Grafana),
`http://localhost:9090` (Prometheus) and `http://localhost:9093` (Alertmanager):

```sh
ssh -L 3000:127.0.0.1:3000 -L 9090:127.0.0.1:9090 -L 9093:127.0.0.1:9093 <admin>@is-servicedesk.duckdns.org
```

Log in to Grafana as `admin` / `admin` and set a new password when asked. The
dashboards are in the **IS - Service Desk** folder.

## 10. Backups (§10)

```sh
sudo install -m 0644 /srv/servicedesk/deploy/cron/servicedesk-backup /etc/cron.d/servicedesk-backup
sudo -u servicedesk /srv/servicedesk/deploy/backup/backup.sh
sudo ls -l /var/backups/servicedesk/
cat /var/lib/prometheus/node-exporter/servicedesk_backup.prom
```

The script prints `Wrote /var/backups/servicedesk/servicedesk-YYYYMMDD-HHMMSS.dump
(N bytes)`, and the `.prom` file shows `servicedesk_backup_last_exit_status 0`.
From now on it runs at 03:00 every night as `servicedesk` and keeps the newest
7 dumps. Its messages are in `journalctl -t servicedesk-backup`.

## 11. Verify

```sh
# HTTP redirects to HTTPS; the site loads over HTTP/2.
curl -sI http://is-servicedesk.duckdns.org/ | head -3
curl -sIL https://is-servicedesk.duckdns.org/ | grep -E '^HTTP|^location'
# The API answers through nginx; /metrics is not public.
curl -s https://is-servicedesk.duckdns.org/api/incidents
curl -s -o /dev/null -w '%{http_code}\n' https://is-servicedesk.duckdns.org/metrics    # 404
# Every Prometheus target is up.
curl -s http://127.0.0.1:9090/api/v1/targets \
  | python3 -c 'import json,sys; [print(t["labels"]["job"], t["health"], t["lastError"]) for t in json.load(sys.stdin)["data"]["activeTargets"]]'
```

All seven targets (`prometheus`, `node`, `postgres`, `nginx`, `servicedesk`,
`blackbox_web`, `blackbox_api`) must say `up`.

Send a test alert email. It arrives at `uo301022@uniovi.es` about 30 seconds
later and clears itself after 5 minutes:

```sh
amtool alert add TestAlert summary='Test alert from is-servicedesk' \
  --alertmanager.url=http://127.0.0.1:9093
```

If no email comes, check `journalctl -u prometheus-alertmanager` for SMTP errors.

Finally, log in on `https://is-servicedesk.duckdns.org`, open the incident
list and an incident, and confirm a dump exists in `/var/backups/servicedesk/`.

## Updating to a new version (§11)

```sh
sudo /srv/servicedesk/deploy/deploy.sh
```

It pulls, installs Python dependencies, runs the (idempotent) schema setup,
rebuilds the front end, restarts the API and reloads nginx, stopping at the
first error. It does **not** copy configuration into `/etc`. If a commit
changes a file under `deploy/` that is installed elsewhere (see
[What goes where](#what-goes-where)), repeat that file's `install` command
from this guide and restart or reload its service:

| Changed | Then |
|---|---|
| nginx files | `sudo nginx -t && sudo systemctl reload nginx` |
| `systemd/servicedesk.service` | `sudo systemctl daemon-reload && sudo systemctl restart servicedesk` |
| `prometheus/prometheus.yml`, `rules/` | `sudo systemctl reload prometheus` |
| `prometheus/alertmanager.yml` | `sudo systemctl reload prometheus-alertmanager` |
| `prometheus/blackbox.yml` | `sudo systemctl reload prometheus-blackbox-exporter` |
| `defaults/<package>` | `sudo systemctl restart <package>` |
| Grafana provisioning or dashboards | `sudo systemctl restart grafana-server` |

`gunicorn.conf.py` and `backup/backup.sh` are used straight from the checkout,
so `deploy.sh` (or the next backup run) picks them up.

## Restoring a backup (§10.3)

Run on the server as the admin user.

1. Choose the dump:
   ```sh
   sudo ls -l /var/backups/servicedesk/
   ```
2. Stop the app:
   ```sh
   sudo systemctl stop servicedesk
   ```
3. Recreate the database:
   ```sh
   sudo -u postgres dropdb servicedesk
   sudo -u postgres createdb -O servicedesk_owner servicedesk
   ```
4. Restore as the owner (replace `<file>`):
   ```sh
   sudo -u servicedesk sh -c 'set -a; . /srv/servicedesk/.env; \
     PGPASSWORD="$POSTGRES_PASSWORD" pg_restore -h 127.0.0.1 -U "$POSTGRES_USER" \
     -d "$POSTGRES_DB" --exit-on-error /var/backups/servicedesk/<file>.dump'
   ```
5. Re-apply the runtime role's grants:
   ```sh
   sudo -u servicedesk sh -c 'cd /srv/servicedesk && .venv/bin/python -m app.backend.db.setup'
   ```
6. Start the app:
   ```sh
   sudo systemctl start servicedesk
   ```
7. Check: log in on the website, open the incident list and an incident with comments.

`dropdb` fails with "database is being accessed by other users" if something
still holds a connection. postgres_exporter connects to the `postgres`
database, not `servicedesk`, so it does not block this.

## Where to look

| What | Command |
|---|---|
| API logs | `journalctl -u servicedesk` |
| nginx | `/var/log/nginx/access.log`, `/var/log/nginx/error.log` |
| Backups | `journalctl -t servicedesk-backup` |
| Certificate renewals | `sudo certbot certificates`, `/var/log/letsencrypt/` |
| Monitoring services | `journalctl -u prometheus`, `-u prometheus-alertmanager`, `-u grafana-server`, ... |
