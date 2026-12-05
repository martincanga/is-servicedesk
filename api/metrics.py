import os

from prometheus_client import CollectorRegistry
from prometheus_flask_exporter import PrometheusMetrics
from prometheus_flask_exporter.multiprocess import GunicornInternalPrometheusMetrics


def register_metrics(app):
    """Serve request counts and latencies by method, endpoint and status at /metrics."""
    # Gunicorn workers write their samples to files in this directory, and
    # /metrics on any worker adds up all of them.
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return GunicornInternalPrometheusMetrics(app, group_by="endpoint")
    # A private registry lets one process build several apps, as the tests do.
    return PrometheusMetrics(app, group_by="endpoint", registry=CollectorRegistry())
