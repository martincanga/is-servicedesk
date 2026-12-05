"""Initialize the schema and grant the dedicated runtime role its privileges.

Run from the repository root: python -m app.backend.db.setup
Administrator credentials are used only by this provisioning command.
"""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from sqlalchemy.engine import URL, make_url

from app.backend import create_app

from .models import db


def main():
    load_dotenv(Path(__file__).resolve().parents[3] / ".env")
    runtime = make_url(os.environ["DATABASE_URL"])
    admin_user = os.environ["POSTGRES_USER"]
    admin_password = os.environ["POSTGRES_PASSWORD"]
    if runtime.username == admin_user:
        raise RuntimeError("DATABASE_URL must use a dedicated runtime user")

    admin_url = URL.create(
        "postgresql+psycopg",
        username=admin_user,
        password=admin_password,
        host=runtime.host,
        port=runtime.port,
        database=runtime.database,
    )
    app = create_app({"SQLALCHEMY_DATABASE_URI": admin_url})
    with app.app_context():
        db.create_all()
        db.engine.dispose()

    with psycopg.connect(
        host=runtime.host,
        port=runtime.port,
        dbname=runtime.database,
        user=admin_user,
        password=admin_password,
    ) as conn:
        role = sql.Identifier(runtime.username)
        existing = conn.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s", (runtime.username,)
        ).fetchone()
        if not existing:
            conn.execute(sql.SQL("CREATE ROLE {}").format(role))
        # A new role has no other attributes, and a non-superuser administrator
        # (CREATEROLE only) may not even mention SUPERUSER, CREATEDB, REPLICATION
        # or BYPASSRLS, so only the attributes it can manage are set here.
        conn.execute(
            sql.SQL("ALTER ROLE {} LOGIN NOCREATEROLE PASSWORD {}").format(
                role, sql.Literal(runtime.password)
            )
        )

        # The API needs data access, not schema ownership or object creation.
        conn.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
        conn.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(runtime.database), role
            )
        )
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
        conn.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
                "public.users, public.incidents, public.comments TO {}"
            ).format(role)
        )
        conn.execute(
            sql.SQL(
                "GRANT USAGE ON SEQUENCE public.users_id_seq, "
                "public.incidents_id_seq, public.comments_id_seq TO {}"
            ).format(role)
        )

    print(f"Schema ready; runtime role {runtime.username} has application data access.")


if __name__ == "__main__":
    main()
