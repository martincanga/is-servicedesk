import click
from email_validator import EmailNotValidError, validate_email
from sqlalchemy.exc import IntegrityError

from .models import User, db

MAX_LENGTH = 255


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create missing tables, native enums and indexes (not a migration)."""
        db.create_all()
        click.echo("Database schema initialized.")

    @app.cli.command("create-user")
    @click.option("--name", required=True)
    @click.option("--email", required=True)
    @click.password_option()
    def create_user(name, email, password):
        """Insert a user with a Werkzeug password hash."""
        if not name or not password:
            raise click.ClickException("Name and password must not be empty.")
        if len(name) > MAX_LENGTH or len(email) > MAX_LENGTH:
            raise click.ClickException(f"Name and email must fit {MAX_LENGTH} characters.")
        try:
            validate_email(email, check_deliverability=False, test_environment=True)
        except EmailNotValidError:
            raise click.ClickException("Invalid email address") from None

        user = User(name=name, email=email)
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            raise click.ClickException("A user with that email already exists.") from None
        click.echo(f"Created user {user.id}.")
