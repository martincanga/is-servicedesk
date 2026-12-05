#!/bin/bash
# Nightly PostgreSQL dump (DEPLOYMENT_SPEC.md §10.2), run by cron as servicedesk.
# Keeps the newest 7 dumps and reports the outcome to node_exporter's textfile
# collector (§9.2). Messages go to stderr and to syslog (journalctl -t servicedesk-backup).
set -uo pipefail

ENV_FILE=/srv/servicedesk/.env
BACKUP_DIR=/var/backups/servicedesk
METRICS_FILE=/var/lib/prometheus/node-exporter/servicedesk_backup.prom
KEEP=7

log() {
    echo "$*" >&2
    logger -t servicedesk-backup -- "$*" 2>/dev/null || true
}

# Value of KEY in the .env file, without surrounding quotes. Not sourced, so
# the file is only read, never executed.
env_value() {
    sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1 | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

# Value of a metric in the previous metrics file, so a failed run keeps the
# last success's timestamp and size.
previous_metric() {
    awk -v name="$1" '$1 == name { print $2 }' "$METRICS_FILE" 2>/dev/null
}

write_metrics() {
    local tmp
    # Same directory, so the rename is atomic; the collector ignores names not ending in .prom.
    tmp=$(mktemp "$(dirname "$METRICS_FILE")/.servicedesk_backup.XXXXXX") || return 1
    cat > "$tmp" <<EOF
# HELP servicedesk_backup_last_run_timestamp_seconds When the last backup run finished.
# TYPE servicedesk_backup_last_run_timestamp_seconds gauge
servicedesk_backup_last_run_timestamp_seconds $(date +%s)
# HELP servicedesk_backup_last_exit_status Exit status of the last backup run (0 = success).
# TYPE servicedesk_backup_last_exit_status gauge
servicedesk_backup_last_exit_status $status
# HELP servicedesk_backup_last_success_timestamp_seconds When the last successful dump finished (0 = never).
# TYPE servicedesk_backup_last_success_timestamp_seconds gauge
servicedesk_backup_last_success_timestamp_seconds $last_success
# HELP servicedesk_backup_last_size_bytes Size of the last successful dump.
# TYPE servicedesk_backup_last_size_bytes gauge
servicedesk_backup_last_size_bytes $last_size
EOF
    if ! { chmod 0644 "$tmp" && mv -f "$tmp" "$METRICS_FILE"; }; then
        rm -f "$tmp"
        return 1
    fi
}

backup() {
    local user password database port name tmp error

    user=$(env_value POSTGRES_USER)
    password=$(env_value POSTGRES_PASSWORD)
    database=$(env_value POSTGRES_DB)
    port=$(env_value POSTGRES_PORT)
    if [[ -z $user || -z $password || -z $database ]]; then
        log "POSTGRES_USER, POSTGRES_PASSWORD and POSTGRES_DB must be set in $ENV_FILE"
        return 1
    fi

    name="servicedesk-$(date +%Y%m%d-%H%M%S).dump"
    tmp=$(mktemp "$BACKUP_DIR/.$name.XXXXXX") || return 1
    if ! error=$(PGPASSWORD=$password pg_dump -Fc -h 127.0.0.1 -p "${port:-5432}" \
            -U "$user" -f "$tmp" "$database" 2>&1); then
        rm -f "$tmp"
        log "pg_dump failed: $error"
        return 1
    fi
    mv "$tmp" "$BACKUP_DIR/$name" || return 1
    last_success=$(date +%s)
    last_size=$(stat -c %s "$BACKUP_DIR/$name")
    log "Wrote $BACKUP_DIR/$name ($last_size bytes)"

    # Only after a good dump: keep the newest $KEEP. Names sort by time.
    find "$BACKUP_DIR" -maxdepth 1 -type f -name 'servicedesk-*.dump' -printf '%f\n' \
        | sort -r | tail -n +$((KEEP + 1)) \
        | while read -r old; do
            rm -f -- "${BACKUP_DIR:?}/$old" && log "Deleted $old"
        done
    # Leftovers of runs that were killed mid-dump.
    find "$BACKUP_DIR" -maxdepth 1 -type f -name '.servicedesk-*.dump.*' -mmin +1440 -delete
}

umask 077
last_success=$(previous_metric servicedesk_backup_last_success_timestamp_seconds)
last_size=$(previous_metric servicedesk_backup_last_size_bytes)
last_success=${last_success:-0}
last_size=${last_size:-0}

backup
status=$?
if ! write_metrics; then
    log "Could not write $METRICS_FILE"
    [[ $status -eq 0 ]] && status=1
fi
[[ $status -eq 0 ]] || log "Backup failed (status $status)"
exit "$status"
