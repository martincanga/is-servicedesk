#!/bin/bash
# Update the running deployment to the latest commit (DEPLOYMENT_SPEC.md §11).
# Run as the admin user: sudo /srv/servicedesk/deploy/deploy.sh
# Stops at the first failing step. Changed files under deploy/ that live in
# /etc (nginx, Prometheus, Grafana, ...) still have to be copied by hand.
set -euo pipefail

APP_DIR=/srv/servicedesk

# Run a command as the app user, from the current directory.
as_app() {
    sudo -u servicedesk -H env COREPACK_ENABLE_DOWNLOAD_PROMPT=0 "$@"
}

step() {
    echo "==> $*"
}

# Everything runs from inside a function: bash has read all of it before
# `git pull` can replace this file.
main() {
    if [[ $EUID -ne 0 ]]; then
        echo "Run with sudo: sudo $0" >&2
        exit 1
    fi
    cd "$APP_DIR"

    step "Pulling the latest code"
    as_app git -C "$APP_DIR" pull --ff-only

    step "Installing Python dependencies"
    as_app .venv/bin/pip install --quiet -r requirements.txt

    step "Updating the database schema and runtime role"
    as_app .venv/bin/python -m app.backend.db.setup

    step "Building the front end"
    cd "$APP_DIR/web"
    as_app pnpm install --frozen-lockfile
    as_app pnpm build
    cd "$APP_DIR"

    step "Restarting the API"
    systemctl restart servicedesk

    step "Reloading nginx"
    nginx -t
    systemctl reload nginx

    step "Done"
    systemctl --no-pager --lines=0 status servicedesk
}

main "$@"
