# IS - Service Desk API — Specification

| | |
|---|---|
| Version | 1.0.0 |
| Language | Python 3.11+ |
| Web framework | Flask 3 |
| ORM | Flask-SQLAlchemy (SQLAlchemy 2) |
| Authentication | JWT (Flask-JWT-Extended), passwords hashed with Werkzeug |
| Database | PostgreSQL |
| Format | JSON (`Content-Type: application/json`), UTF-8 |
| Machine-readable spec | [`openapi.yaml`](openapi.yaml) (OpenAPI 3.0.3) |

## 1. Endpoints

| Method | Path | Auth | Description | Success | Errors |
|---|---|---|---|---|---|
| POST | `/api/auth/login` | none | Log in with email and password | 200 | 400, 401 |
| POST | `/api/auth/refresh` | refresh token | Get a new access token | 200 | 401 |
| GET | `/api/incidents` | access token | List incidents (paginated) | 200 | 400, 401 |
| GET | `/api/incidents/{id}` | access token | Get one incident | 200 | 401, 404 |
| POST | `/api/incidents` | access token | Create an incident | 201 | 400, 401 |
| PUT | `/api/incidents/{id}` | access token | Replace an incident | 200 | 400, 401, 404 |
| DELETE | `/api/incidents/{id}` | access token | Delete an incident and its comments | 204 | 401, 404 |
| GET | `/api/incidents/{id}/comments` | access token | List the comments of an incident | 200 | 401, 404 |
| POST | `/api/incidents/{id}/comments` | access token | Add a comment to an incident | 201 | 400, 401, 404 |

There are no endpoints to manage users. Users are inserted directly into the database.

### 1.1 Authentication

Tokens are sent in the header `Authorization: Bearer <token>`.

| Token | Lifetime | Used for |
|---|---|---|
| Access token | 1 hour | Every endpoint except login and refresh |
| Refresh token | 30 days | `POST /api/auth/refresh` only |

The token identity (`sub` claim) is the user's `id`.

#### `POST /api/auth/login`
Request:
```json
{ "email": "ana@example.com", "password": "s3cret" }
```
Response `200`:
```json
{ "access_token": "eyJ...", "refresh_token": "eyJ..." }
```
If the email does not exist or the password does not match the stored hash, the response is `401`.

#### `POST /api/auth/refresh`
Send the refresh token in the `Authorization` header. Response `200`:
```json
{ "access_token": "eyJ..." }
```

### 1.2 Incidents

#### `GET /api/incidents`
Returns incidents newest first (by `created_at`), one page at a time.

| Query parameter | Type | Default | Limits |
|---|---|---|---|
| `page` | integer | 1 | ≥ 1 |
| `per_page` | integer | 10 | 1–50 |

Values outside these limits return `400`. A `page` past the last page returns an empty `items` list.

```json
{
  "items": [
    {
      "id": 42,
      "title": "Database server unreachable",
      "description": "The primary database stopped answering connections at 09:14.",
      "priority": "high",
      "status": "open",
      "created_at": "2026-12-05T09:20:11+00:00",
      "updated_at": "2026-12-05T09:20:11+00:00"
    }
  ],
  "page": 1,
  "per_page": 10,
  "total": 57,
  "pages": 6
}
```

#### `GET /api/incidents/{id}`
Returns one incident (same shape as an item above). `404` if it does not exist.

#### `POST /api/incidents`

| Field | Type | Required |
|---|---|---|
| `title` | string (1–255) | yes |
| `description` | string | yes |
| `priority` | `low` \| `medium` \| `high` | yes |

`status` is set to `open`. `id`, `created_at` and `updated_at` are set by the server.
Response: `201` with the new incident.

#### `PUT /api/incidents/{id}`
Full replacement. All fields are required:

| Field | Type |
|---|---|
| `title` | string (1–255) |
| `description` | string |
| `priority` | `low` \| `medium` \| `high` |
| `status` | `open` \| `in_progress` \| `closed` |

`updated_at` is refreshed. Response: `200` with the updated incident.

#### `DELETE /api/incidents/{id}`
Deletes the incident and all of its comments. Response: `204 No Content`.

### 1.3 Comments

#### `GET /api/incidents/{id}/comments`
Returns the comments of the incident, oldest first (by `created_at`). `404` if the incident does not exist.

```json
[
  {
    "id": 7,
    "incident_id": 42,
    "user_id": 3,
    "user_name": "Ana García",
    "comment": "Failover to the replica completed, investigating root cause.",
    "created_at": "2026-12-05T09:31:02+00:00"
  }
]
```

`user_name` is the author's `users.name`, included so clients can show who wrote the comment without a user endpoint. `user_id` and `user_name` are both `null` if the author has been deleted.

#### `POST /api/incidents/{id}/comments`

| Field | Type | Required |
|---|---|---|
| `comment` | string (non-empty) | yes |

`user_id` is taken from the access token. Response: `201` with the new comment. `404` if the incident does not exist.

### 1.4 Errors
Every error response has the same body:

```json
{ "error": "not_found", "message": "Incident 42 not found" }
```

| HTTP | `error` | When |
|---|---|---|
| 400 | `bad_request` | Invalid JSON, missing required field, wrong type, unknown enum value, unknown field, invalid pagination parameter |
| 401 | `unauthorized` | Missing, invalid or expired token; wrong token type; wrong login credentials |
| 404 | `not_found` | Incident id does not exist |
| 500 | `internal_error` | Unexpected server error |

Flask-JWT-Extended returns `{"msg": ...}` by default, so its error loaders must be overridden to return this format.

## 2. Classes

### 2.1 Class diagram

```
┌────────────────────────┐            ┌────────────────────────┐            ┌────────────────────────┐
│          User          │            │        Comment         │            │        Incident        │
├────────────────────────┤ 0..1  0..* ├────────────────────────┤ 0..*     1 ├────────────────────────┤
│ id: int                │────────────│ id: int                │───────────◆│ id: int                │
│ name: str              │            │ incident_id: int (FK)  │            │ title: str             │
│ email: str (unique)    │            │ user_id: int | None(FK)│            │ description: str       │
│ password_hash: str     │            │ comment: str           │            │ priority: Priority     │
├────────────────────────┤            │ created_at: datetime   │            │ status: Status         │
│ set_password(pw)       │            ├────────────────────────┤            │ created_at: datetime   │
│ check_password(pw):bool│            │ to_dict() -> dict      │            │ updated_at: datetime   │
└────────────────────────┘            └────────────────────────┘            ├────────────────────────┤
                                                                            │ to_dict() -> dict      │
        «enum» Priority: low | medium | high                                └────────────────────────┘
        «enum» Status:   open | in_progress | closed
```

- An `Incident` owns its `Comment`s: deleting the incident deletes its comments.
- A `User` writes `Comment`s: deleting the user keeps the comments and sets their `user_id` to `NULL`.

### 2.2 Models (`api/db/models.py`)

```python
import enum
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def pg_enum(enum_cls: type[enum.Enum], name: str) -> Enum:
    # Store the enum's values ("in_progress"), not its member names ("IN_PROGRESS")
    return Enum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])


class Priority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Status(str, enum.Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    comments: Mapped[list["Comment"]] = relationship(
        back_populates="user", passive_deletes=True)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Incident(db.Model):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[Priority] = mapped_column(pg_enum(Priority, "priority"), nullable=False)
    status: Mapped[Status] = mapped_column(
        pg_enum(Status, "status"), nullable=False, default=Status.OPEN)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    comments: Mapped[list["Comment"]] = relationship(
        back_populates="incident",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Comment.created_at",
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "priority": self.priority.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class Comment(db.Model):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow)

    incident: Mapped[Incident] = relationship(back_populates="comments")
    user: Mapped[User | None] = relationship(back_populates="comments")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "incident_id": self.incident_id,
            "user_id": self.user_id,
            "user_name": self.user.name if self.user else None,
            "comment": self.comment,
            "created_at": self.created_at.isoformat(),
        }
```

### 2.3 Routes

Two Flask `Blueprint`s, both under `/api`:

| Endpoint | Module | Function | Decorator |
|---|---|---|---|
| `POST /api/auth/login` | `api/auth.py` | `login()` | — |
| `POST /api/auth/refresh` | `api/auth.py` | `refresh()` | `@jwt_required(refresh=True)` |
| `GET /api/incidents` | `api/routes.py` | `list_incidents()` | `@jwt_required()` |
| `GET /api/incidents/<int:id>` | `api/routes.py` | `get_incident(id)` | `@jwt_required()` |
| `POST /api/incidents` | `api/routes.py` | `create_incident()` | `@jwt_required()` |
| `PUT /api/incidents/<int:id>` | `api/routes.py` | `update_incident(id)` | `@jwt_required()` |
| `DELETE /api/incidents/<int:id>` | `api/routes.py` | `delete_incident(id)` | `@jwt_required()` |
| `GET /api/incidents/<int:id>/comments` | `api/routes.py` | `list_comments(id)` | `@jwt_required()` |
| `POST /api/incidents/<int:id>/comments` | `api/routes.py` | `create_comment(id)` | `@jwt_required()` |

```python
# api/auth.py
from flask import Blueprint, jsonify, request
from flask_jwt_extended import (create_access_token, create_refresh_token,
                                get_jwt_identity, jwt_required)
from .models import db, User

auth = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth.post("/login")
def login(): ...        # 200 {access_token, refresh_token} | 401
                        # tokens created with identity=str(user.id)

@auth.post("/refresh")
@jwt_required(refresh=True)
def refresh(): ...      # 200 {access_token}
```

```python
# api/routes.py
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from .models import db, Incident, Comment, Priority, Status

api = Blueprint("api", __name__, url_prefix="/api")


@api.get("/incidents")
@jwt_required()
def list_incidents(): ...             # 200 IncidentPage

@api.get("/incidents/<int:id>")
@jwt_required()
def get_incident(id: int): ...        # 200 Incident

@api.post("/incidents")
@jwt_required()
def create_incident(): ...            # 201 Incident

@api.put("/incidents/<int:id>")
@jwt_required()
def update_incident(id: int): ...     # 200 Incident

@api.delete("/incidents/<int:id>")
@jwt_required()
def delete_incident(id: int): ...     # 204

@api.get("/incidents/<int:id>/comments")
@jwt_required()
def list_comments(id: int): ...       # 200 [Comment]

@api.post("/incidents/<int:id>/comments")
@jwt_required()
def create_comment(id: int): ...      # 201 Comment, user_id = int(get_jwt_identity())
```

### 2.4 Configuration

| Environment variable | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://user:password@host:5432/dbname` |
| `JWT_SECRET_KEY` | Secret used to sign the tokens |

```python
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=1)
app.config["JWT_REFRESH_TOKEN_EXPIRES"] = timedelta(days=30)
```

## 3. Database (PostgreSQL)

```sql
CREATE TYPE priority AS ENUM ('low', 'medium', 'high');
CREATE TYPE status   AS ENUM ('open', 'in_progress', 'closed');

CREATE TABLE users (
    id             SERIAL PRIMARY KEY,
    name           VARCHAR(255) NOT NULL,
    email          VARCHAR(255) NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL
);

CREATE TABLE incidents (
    id           SERIAL PRIMARY KEY,
    title        VARCHAR(255) NOT NULL,
    description  TEXT         NOT NULL,
    priority     priority     NOT NULL,
    status       status       NOT NULL DEFAULT 'open',
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE comments (
    id           SERIAL PRIMARY KEY,
    incident_id  INTEGER     NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    user_id      INTEGER              REFERENCES users(id)     ON DELETE SET NULL,
    comment      TEXT        NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_comments_incident_id ON comments(incident_id);
```

## 4. Dependencies (`requirements.txt`)

```
Flask>=3.0
Flask-SQLAlchemy>=3.1
SQLAlchemy>=2.0
Flask-JWT-Extended>=4.6
psycopg[binary]>=3.1
```
