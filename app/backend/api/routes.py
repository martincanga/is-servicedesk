from flask import Blueprint, jsonify
from flask_jwt_extended import get_jwt_identity, jwt_required
from werkzeug.exceptions import BadRequest, NotFound

from ..db.models import Comment, Incident, Priority, Status, db, utcnow
from .validation import body, pagination

api = Blueprint("api", __name__, url_prefix="/api")

# PostgreSQL INTEGER identifiers cannot exceed this value.
MAX_ID = 2147483647
MAX_TITLE_LENGTH = 255


def incident_or_404(id):
    incident = db.session.get(Incident, id) if id <= MAX_ID else None
    if incident is None:
        raise NotFound(f"Incident {id} not found")
    return incident


def incident_body(update=False):
    fields = ["title", "description", "priority"]
    enums = {"priority": Priority}
    if update:
        fields.append("status")
        enums["status"] = Status

    data = body(fields, nonempty=("title", "description"), enums=enums)
    if len(data["title"]) > MAX_TITLE_LENGTH:
        raise BadRequest(f"'title' must be at most {MAX_TITLE_LENGTH} characters")
    return data


@api.get("/incidents")
@jwt_required()
def list_incidents():
    page = pagination("page", 1)
    per_page = pagination("per_page", 10, 50)
    total = db.session.scalar(db.select(db.func.count()).select_from(Incident))

    offset = (page - 1) * per_page
    if offset >= total:
        items = []
    else:
        query = (
            db.select(Incident)
            .order_by(Incident.created_at.desc(), Incident.id.desc())
            .offset(offset)
            .limit(per_page)
        )
        items = db.session.scalars(query).all()

    return jsonify(
        items=[item.to_dict() for item in items],
        page=page,
        per_page=per_page,
        total=total,
        pages=(total + per_page - 1) // per_page,
    )


@api.get("/incidents/<int:id>")
@jwt_required()
def get_incident(id):
    return jsonify(incident_or_404(id).to_dict())


@api.post("/incidents")
@jwt_required()
def create_incident():
    incident = Incident(**incident_body())
    db.session.add(incident)
    db.session.commit()
    return jsonify(incident.to_dict()), 201


@api.put("/incidents/<int:id>")
@jwt_required()
def update_incident(id):
    incident = incident_or_404(id)
    for field, value in incident_body(update=True).items():
        setattr(incident, field, value)
    incident.updated_at = utcnow()
    db.session.commit()
    return jsonify(incident.to_dict())


@api.delete("/incidents/<int:id>")
@jwt_required()
def delete_incident(id):
    db.session.delete(incident_or_404(id))
    db.session.commit()
    return "", 204


@api.get("/incidents/<int:id>/comments")
@jwt_required()
def list_comments(id):
    incident_or_404(id)
    query = (
        db.select(Comment)
        .where(Comment.incident_id == id)
        .order_by(Comment.created_at, Comment.id)
    )
    comments = db.session.scalars(query).all()
    return jsonify([comment.to_dict() for comment in comments])


@api.post("/incidents/<int:id>/comments")
@jwt_required()
def create_comment(id):
    incident_or_404(id)
    data = body(("comment",), nonempty=("comment",))
    comment = Comment(incident_id=id, user_id=int(get_jwt_identity()), **data)
    db.session.add(comment)
    db.session.commit()
    return jsonify(comment.to_dict()), 201
