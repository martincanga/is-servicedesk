"""Gunicorn settings for the servicedesk systemd service (DEPLOYMENT_SPEC.md §5.5)."""
import multiprocessing

from prometheus_flask_exporter.multiprocess import GunicornInternalPrometheusMetrics

bind = "127.0.0.1:5000"
workers = 2 * multiprocessing.cpu_count() + 1

# Errors go to stderr, which systemd sends to the journal. nginx keeps the access log.
errorlog = "-"


def child_exit(server, worker):
    # Tell the multiprocess collector this worker is gone, so its live gauges stop counting.
    GunicornInternalPrometheusMetrics.mark_process_dead_on_child_exit(worker.pid)
