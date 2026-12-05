"""Convenience launcher: translate root .env into the suite's environment.

Run with the repository's Python venv; Java 21 must be selected via JAVA_HOME.
Explicit E2E_* environment values take precedence. No credentials are printed.
"""
import os
from pathlib import Path
import subprocess

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

root = Path(__file__).resolve().parents[2]
values = dotenv_values(root / '.env')
url = make_url(os.environ.get('DATABASE_URL') or values['DATABASE_URL'])
environment = os.environ.copy()
defaults = {
    'E2E_BASE_URL': 'http://127.0.0.1:4321',
    'E2E_JDBC_URL': f'jdbc:postgresql://{url.host}:{url.port or 5432}/{url.database}',
    'E2E_DB_USER': url.username,
    'E2E_DB_PASSWORD': url.password,
}
for key, value in defaults.items():
    environment.setdefault(key, value)
raise SystemExit(subprocess.call(['mvn', '-B', '-ntp', 'test'], cwd=root / 'tests/e2e', env=environment))
