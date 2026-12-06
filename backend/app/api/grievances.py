"""Grievance API blueprint."""

import json
import math

from flask import Blueprint, g, jsonify, request

from app.schemas.grievance import (
    AssignDepartmentRequest,
    FeedbackRequest,
    GrievanceCreateRequest,
    NoteRequest,
    StatusUpdateRequest,
)
from app.services import grievance_service
from app.utils.decorators import auth_required, roles_required

grievances_bp = Blueprint("grievances", __name__, url_prefix="/api/grievances")


def _parse_json_or_form_create() -> tuple[dict, list]:
    if request.content_type and "multipart/form-data" in request.content_type:
        form = request.form
        raw_loc = form.get("location")
        raw_detected = form.get("locationDetected")
        try:
            loc = json.loads(raw_loc) if raw_loc and raw_loc.strip().startswith("{") else raw_loc
        except json.JSONDecodeError:
            loc = raw_loc
        try:
            detected = json.loads(raw_detected) if raw_detected else None
        except json.JSONDecodeError:
            detected = None

        raw_coords = form.get("coordinates")
        try:
            coords = (
                json.loads(raw_coords)
                if raw_coords and raw_coords.strip().startswith("{")
                else raw_coords
            )
        except json.JSONDecodeError:
            coords = raw_coords

        payload = {
            "title": form.get("title", ""),
            "description": form.get("description", ""),
            "category": form.get("category") or None,
            "location": loc,
            "locationDetected": detected,
            "coordinates": coords,
            "locationSource": form.get("locationSource") or None,
            "citizenPhone": form.get("citizenPhone") or None,
            "privacyConsent": str(form.get("privacyConsent", "")).lower() in ("true", "1", "yes"),
            "dateOfIncident": form.get("dateOfIncident") or None,
        }
        files = list(request.files.getlist("liveEvidence")) + list(request.files.getlist("images"))
        return payload, files

    return (request.get_json(silent=True) or {}), []


@grievances_bp.get("/stats")
@auth_required
def stats():
    """Return dashboard statistics scoped to the authenticated user."""
    return jsonify(grievance_service.get_stats(g.current_user)), 200


@grievances_bp.post("")
@auth_required
def create():
    """Create a new grievance (JSON or multipart/form-data)."""
    raw_data, files = _parse_json_or_form_create()
    validated = GrievanceCreateRequest.model_validate(raw_data)
    grievance = grievance_service.create_grievance(
        user=g.current_user,
        data=validated.model_dump(),
        evidence_files=files,
        base_url=request.host_url,
    )
    return jsonify({"grievance": grievance.to_dict(include_internal=False)}), 201


@grievances_bp.get("")
@auth_required
def list_all():
    """List grievances with filtering and pagination."""
    page = request.args.get("page", default=1, type=int)
    limit = request.args.get("limit", default=20, type=int)
    filters = {
        "status": request.args.get("status"),
        "priority": request.args.get("priority"),
        "category": request.args.get("category"),
        "department": request.args.get("department"),
        "search": request.args.get("search"),
    }
    items, total = grievance_service.list_grievances(
        g.current_user, filters=filters, page=page, limit=limit
    )
    include_internal = g.current_user.role in ("admin", "department")
    return (
        jsonify(
            {
                "grievances": [item.to_dict(include_internal=include_internal) for item in items],
                "pagination": {
                    "total": total,
                    "page": max(1, page),
                    "limit": min(max(1, limit), 100),
                    "pages": math.ceil(total / min(max(1, limit), 100)) if total > 0 else 0,
                },
            }
        ),
        200,
    )


@grievances_bp.get("/track/<string:tracking_id>")
def track(tracking_id: str):
    """Publicly track a grievance by tracking ID (citizen/public history only)."""
    grievance = grievance_service.get_public_grievance(tracking_id)
    return jsonify({"grievance": grievance.to_public_dict()}), 200


@grievances_bp.get("/<int:grievance_id>")
@auth_required
def get_by_id(grievance_id: int):
    """Get a single grievance by ID."""
    grievance = grievance_service.get_grievance_for_user(grievance_id, g.current_user)
    include_internal = g.current_user.role in ("admin", "department")
    return jsonify({"grievance": grievance.to_dict(include_internal=include_internal)}), 200


@grievances_bp.patch("/<int:grievance_id>/status")
@auth_required
@roles_required("admin", "department")
def update_status(grievance_id: int):
    """Update grievance status (admin or department staff)."""
    payload = StatusUpdateRequest.model_validate(request.get_json(silent=True) or {})
    grievance = grievance_service.get_grievance_for_user(grievance_id, g.current_user)
    updated = grievance_service.update_status(
        grievance, g.current_user, payload.status, payload.note, payload.reason
    )
    return jsonify({"grievance": updated.to_dict(include_internal=True)}), 200


@grievances_bp.patch("/<int:grievance_id>/assign")
@auth_required
@roles_required("admin")
def assign(grievance_id: int):
    """Assign grievance to a department (admin only)."""
    payload = AssignDepartmentRequest.model_validate(request.get_json(silent=True) or {})
    grievance = grievance_service.get_grievance_for_user(grievance_id, g.current_user)
    updated = grievance_service.assign_department(grievance, g.current_user, payload.department)
    return jsonify({"grievance": updated.to_dict(include_internal=True)}), 200


@grievances_bp.patch("/<int:grievance_id>/escalate")
@auth_required
@roles_required("admin")
def escalate(grievance_id: int):
    """Escalate grievance to high priority (admin only)."""
    payload = NoteRequest.model_validate(request.get_json(silent=True) or {})
    grievance = grievance_service.get_grievance_for_user(grievance_id, g.current_user)
    updated = grievance_service.escalate_grievance(grievance, g.current_user, payload.note)
    return jsonify({"grievance": updated.to_dict(include_internal=True)}), 200


@grievances_bp.patch("/<int:grievance_id>/reopen")
@auth_required
@roles_required("admin", "department")
def reopen(grievance_id: int):
    """Reopen a grievance (admin or department staff)."""
    payload = NoteRequest.model_validate(request.get_json(silent=True) or {})
    grievance = grievance_service.get_grievance_for_user(grievance_id, g.current_user)
    updated = grievance_service.reopen_grievance(grievance, g.current_user, payload.note)
    return jsonify({"grievance": updated.to_dict(include_internal=True)}), 200


@grievances_bp.post("/<int:grievance_id>/feedback")
@auth_required
def feedback(grievance_id: int):
    """Submit citizen feedback for a grievance."""
    payload = FeedbackRequest.model_validate(request.get_json(silent=True) or {})
    grievance = grievance_service.get_grievance_for_user(grievance_id, g.current_user)
    updated = grievance_service.submit_feedback(
        grievance,
        g.current_user,
        rating=payload.rating,
        satisfied=payload.satisfied,
        comment=payload.comment,
    )
    return jsonify({"grievance": updated.to_dict(include_internal=False)}), 200


@grievances_bp.post("/<int:grievance_id>/resolution-proof")
@auth_required
@roles_required("admin", "department")
def resolution_proof(grievance_id: int):
    """Upload resolution proof note/images (admin or department staff)."""
    grievance = grievance_service.get_grievance_for_user(grievance_id, g.current_user)
    note = (
        request.form.get("note")
        if request.form
        else (request.get_json(silent=True) or {}).get("note")
    )
    files = list(request.files.getlist("images"))
    updated = grievance_service.add_resolution_proof(
        grievance, g.current_user, note=note, files=files, base_url=request.host_url
    )
    return jsonify({"grievance": updated.to_dict(include_internal=True)}), 200
