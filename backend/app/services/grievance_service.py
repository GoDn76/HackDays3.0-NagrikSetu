"""Grievance lifecycle service layer."""

import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from flask import current_app
from sqlalchemy import or_
from werkzeug.datastructures import FileStorage

from app.extensions import db
from app.models.grievance import (
    Grievance,
    GrievanceAuditLog,
    GrievanceStatusHistory,
    generate_tracking_id,
)
from app.models.user import User
from app.utils.cloudinary_client import upload_image_to_cloudinary
from app.utils.errors import APIError

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
CATEGORY_DEPT_MAP = {
    "Public Infrastructure": "Public Works",
    "Sanitation & Waste": "Sanitation",
    "Water Supply": "Water Authority",
    "Electricity": "Electricity Board",
    "Public Safety": "Municipal Safety",
    "Other": "Manual Review Desk",
}


def _sanitize_filename(name: str) -> str:
    stem = os.path.splitext(name or "evidence")[0]
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", stem).strip("-").lower()
    return cleaned or "evidence"


def save_uploaded_images(
    files: list[FileStorage], subfolder: str, base_url: str
) -> list[dict[str, Any]]:
    """Validate and save uploaded image files to local storage."""
    if not files:
        return []

    max_bytes = int(current_app.config.get("MAX_UPLOAD_MB", 10)) * 1024 * 1024
    upload_root = os.path.abspath(current_app.config["UPLOAD_FOLDER"])
    target_dir = os.path.join(upload_root, subfolder)
    os.makedirs(target_dir, exist_ok=True)

    saved: list[dict[str, Any]] = []
    for file in files[:8]:
        if not file or not file.filename:
            continue
        mime = (file.mimetype or "").lower()
        if mime not in ALLOWED_IMAGE_MIMES:
            raise APIError(
                "Only JPEG, PNG, and WebP images are allowed.",
                "INVALID_FILE_TYPE",
                400,
            )

        data = file.read()
        if len(data) > max_bytes:
            raise APIError(
                "Uploaded image exceeds maximum size limit.",
                "FILE_TOO_LARGE",
                400,
            )

        ext = "jpg" if mime in ("image/jpeg", "image/jpg") else mime.split("/")[1]
        cloud_result = upload_image_to_cloudinary(
            data=data,
            filename=file.filename,
            folder=f"nagrik-setu/{subfolder}",
            fmt=ext,
        )
        if cloud_result:
            saved.append(cloud_result)
            continue

        filename = f"{int(datetime.now(timezone.utc).timestamp())}-{secrets.token_hex(6)}-{_sanitize_filename(file.filename)}.{ext}"
        file_path = os.path.join(target_dir, filename)
        with open(file_path, "wb") as fh:
            fh.write(data)

        public_path = f"/uploads/{subfolder}/{filename}".replace("\\", "/")
        saved.append(
            {
                "url": f"{base_url.rstrip('/')}{public_path}",
                "publicId": f"local/{subfolder}/{filename}",
                "originalName": file.filename,
                "format": ext,
                "bytes": len(data),
                "uploadedAt": datetime.now(timezone.utc).isoformat(),
            }
        )
    return saved


def _extract_location_fields(
    location: str | dict[str, Any] | None,
    location_detected: dict[str, Any] | None,
    coordinates: str | dict[str, Any] | None = None,
    location_source: str | None = None,
) -> tuple[str | None, float | None, float | None, dict[str, Any]]:
    """Normalize location input into text, coordinates, and structured dict."""
    loc_obj: dict[str, Any] = {}
    if isinstance(location, str) and location.strip():
        loc_obj["address"] = location.strip()
    elif isinstance(location, dict):
        loc_obj = dict(location)

    if isinstance(location_detected, dict):
        for key in (
            "landmark",
            "address",
            "city",
            "state",
            "pincode",
            "area",
            "ward",
            "zone",
            "accuracy",
            "source",
            "suggestedAddress",
            "displayAddress",
            "finalAddress",
            "confirmedByUser",
        ):
            if location_detected.get(key) is not None:
                loc_obj[key] = location_detected[key]

    if isinstance(coordinates, dict):
        loc_obj["coordinates"] = coordinates

    lat = loc_obj.get("lat") or (location_detected or {}).get("lat")
    lng = loc_obj.get("lng") or (location_detected or {}).get("lng")
    coords = loc_obj.get("coordinates") or (location_detected or {}).get("coordinates") or {}
    if lat is None and isinstance(coords, dict):
        lat = coords.get("lat")
    if lng is None and isinstance(coords, dict):
        lng = coords.get("lng")

    if lat is None and lng is None and isinstance(location, str) and "," in location:
        parts = [p.strip() for p in location.split(",")]
        if len(parts) == 2:
            try:
                lat, lng = float(parts[0]), float(parts[1])
            except ValueError:
                pass

    try:
        lat_f = float(lat) if lat is not None else None
        lng_f = float(lng) if lng is not None else None
    except (TypeError, ValueError):
        lat_f, lng_f = None, None

    if lat_f is not None and lng_f is not None:
        loc_obj["lat"] = lat_f
        loc_obj["lng"] = lng_f
        loc_obj["coordinates"] = {"lat": lat_f, "lng": lng_f}

    if location_source and not loc_obj.get("source"):
        loc_obj["source"] = location_source

    loc_text = (
        loc_obj.get("finalAddress")
        or loc_obj.get("displayAddress")
        or loc_obj.get("address")
        or loc_obj.get("area")
    )
    return loc_text, lat_f, lng_f, loc_obj


def _classify_for_submission(
    title: str,
    description: str,
    location_text: str | None,
    image_bytes: list[tuple[bytes, str]] | None = None,
) -> dict[str, Any]:
    """Run AI classification if available, otherwise use deterministic keyword fallback."""
    try:
        from app.services.ai.classifier import classify_grievance

        return classify_grievance(
            title=title,
            description=description,
            location_text=location_text,
            images=image_bytes or [],
        )
    except ImportError:
        # Phase 2 fallback before Phase 3 AI package is added
        return {
            "category": "Other",
            "suggestedDepartment": "Manual Review Desk",
            "priority": "medium",
            "confidence": 50,
            "confidenceBand": "Medium",
            "requiresHumanReview": True,
            "detectedLanguage": "English",
            "reason": "Default routing pending AI service.",
            "summary": description[:200],
            "keyDetails": [],
            "aiPath": "fallback",
        }


def create_grievance(
    user: User,
    data: dict[str, Any],
    evidence_files: list[FileStorage] | None = None,
    base_url: str = "",
) -> Grievance:
    """Create a new grievance with tracking ID, classification, and initial history."""
    title = data["title"].strip()
    description = data["description"].strip()
    loc_text, lat, lng, loc_obj = _extract_location_fields(
        data.get("location"),
        data.get("locationDetected"),
        data.get("coordinates"),
        data.get("locationSource"),
    )

    image_bytes: list[tuple[bytes, str]] = []
    for f in evidence_files or []:
        if f and f.mimetype and f.mimetype.lower() in ALLOWED_IMAGE_MIMES:
            raw = f.read()
            f.seek(0)
            image_bytes.append((raw, f.mimetype))

    uploaded_images = save_uploaded_images(evidence_files or [], "grievances/evidence", base_url)

    ai_result = _classify_for_submission(title, description, loc_text, image_bytes)
    final_category = data.get("category") or ai_result.get("category") or "Other"
    final_department = ai_result.get("suggestedDepartment") or CATEGORY_DEPT_MAP.get(
        final_category, "Manual Review Desk"
    )
    final_priority = ai_result.get("priority") or "medium"

    incident_dt = None
    if data.get("dateOfIncident"):
        try:
            incident_dt = datetime.fromisoformat(str(data["dateOfIncident"]).replace("Z", "+00:00"))
        except ValueError:
            incident_dt = None

    grievance = Grievance(
        tracking_id=generate_tracking_id(db.session),
        title=title,
        description=description,
        category=final_category,
        department=final_department,
        priority=final_priority,
        status="submitted",
        user_id=user.id,
        citizen_name=user.name,
        citizen_email=user.email,
        citizen_phone=data.get("citizenPhone") or user.phone,
        location_text=loc_text,
        latitude=lat,
        longitude=lng,
        location_data=loc_obj or None,
        evidence_images=uploaded_images,
        ai_classification=ai_result,
        ai_summary=ai_result.get("summary"),
        ai_key_details=ai_result.get("keyDetails") or [],
        ai_path=ai_result.get("aiPath", "fallback"),
        privacy_consent=bool(data.get("privacyConsent", False)),
        date_of_incident=incident_dt,
    )
    db.session.add(grievance)
    db.session.flush()

    db.session.add(
        GrievanceStatusHistory(
            grievance_id=grievance.id,
            status="submitted",
            note="Grievance submitted by citizen.",
            actor_name=user.name,
            actor_role=user.role,
            actor_id=user.id,
            visibility="citizen",
        )
    )
    db.session.add(
        GrievanceAuditLog(
            grievance_id=grievance.id,
            action="GRIEVANCE_CREATED",
            performed_by={"userId": user.id, "name": user.name, "role": user.role},
            new_value={
                "status": "submitted",
                "category": final_category,
                "department": final_department,
                "priority": final_priority,
                "aiPath": grievance.ai_path,
            },
            reason="Citizen submitted grievance",
            system_generated=False,
        )
    )
    db.session.commit()
    return grievance


def list_grievances(
    user: User,
    filters: dict[str, Any],
    page: int = 1,
    limit: int = 20,
) -> tuple[list[Grievance], int]:
    """List grievances with role-based isolation, filters, and pagination."""
    query = Grievance.query

    if user.role == "citizen":
        query = query.filter(Grievance.user_id == user.id)
    elif user.role == "department" and user.department:
        query = query.filter(Grievance.department == user.department)

    if filters.get("status"):
        query = query.filter(Grievance.status == filters["status"])
    if filters.get("priority"):
        query = query.filter(Grievance.priority == filters["priority"])
    if filters.get("category"):
        query = query.filter(Grievance.category == filters["category"])
    if filters.get("department"):
        query = query.filter(Grievance.department == filters["department"])
    if filters.get("search"):
        term = f"%{filters['search'].strip()}%"
        query = query.filter(
            or_(
                Grievance.title.ilike(term),
                Grievance.tracking_id.ilike(term),
                Grievance.description.ilike(term),
            )
        )

    safe_page = max(1, page)
    safe_limit = min(max(1, limit), 100)
    total = query.count()
    items = (
        query.order_by(Grievance.created_at.desc())
        .offset((safe_page - 1) * safe_limit)
        .limit(safe_limit)
        .all()
    )
    return items, total


def get_grievance_for_user(grievance_id: int, user: User) -> Grievance:
    """Fetch a grievance by ID and enforce citizen ownership."""
    grievance = db.session.get(Grievance, grievance_id)
    if not grievance:
        raise APIError("Grievance not found", "NOT_FOUND", 404)
    if user.role == "citizen" and grievance.user_id != user.id:
        raise APIError("Access denied", "FORBIDDEN", 403)
    return grievance


def get_public_grievance(tracking_id: str) -> Grievance:
    """Fetch a grievance by tracking ID for public tracking."""
    grievance = Grievance.query.filter_by(tracking_id=tracking_id.strip().upper()).first()
    if not grievance:
        raise APIError("No grievance found with this tracking ID", "NOT_FOUND", 404)
    return grievance


def update_status(
    grievance: Grievance,
    actor: User,
    new_status: str,
    note: str | None = None,
    reason: str | None = None,
) -> Grievance:
    """Update grievance status and record status history + audit log."""
    old_status = grievance.status
    grievance.status = new_status

    db.session.add(
        GrievanceStatusHistory(
            grievance_id=grievance.id,
            status=new_status,
            note=note or f"Status updated to {new_status}",
            actor_name=actor.name,
            actor_role=actor.role,
            actor_id=actor.id,
            visibility="citizen",
        )
    )
    db.session.add(
        GrievanceAuditLog(
            grievance_id=grievance.id,
            action="STATUS_UPDATED",
            performed_by={"userId": actor.id, "name": actor.name, "role": actor.role},
            old_value={"status": old_status},
            new_value={"status": new_status},
            reason=reason or note or f"Status updated to {new_status}",
            system_generated=False,
        )
    )
    db.session.commit()
    return grievance


def assign_department(grievance: Grievance, actor: User, department: str) -> Grievance:
    """Assign a grievance to a department and move to in-review if newly submitted."""
    old_department = grievance.department
    grievance.department = department.strip()
    if grievance.status == "submitted":
        grievance.status = "in-review"

    db.session.add(
        GrievanceStatusHistory(
            grievance_id=grievance.id,
            status=grievance.status,
            note=f"Assigned to {grievance.department} department.",
            actor_name=actor.name,
            actor_role=actor.role,
            actor_id=actor.id,
            visibility="citizen",
        )
    )
    db.session.add(
        GrievanceAuditLog(
            grievance_id=grievance.id,
            action="GRIEVANCE_ASSIGNED",
            performed_by={"userId": actor.id, "name": actor.name, "role": actor.role},
            old_value={"department": old_department},
            new_value={"department": grievance.department, "status": grievance.status},
            reason="Assigned by administrator",
            system_generated=False,
        )
    )
    db.session.commit()
    return grievance


def escalate_grievance(grievance: Grievance, actor: User, note: str | None = None) -> Grievance:
    """Escalate a grievance to high priority and escalated status."""
    old_status = grievance.status
    grievance.status = "escalated"
    grievance.priority = "high"

    db.session.add(
        GrievanceStatusHistory(
            grievance_id=grievance.id,
            status="escalated",
            note=note or "Escalated to senior authority for urgent action.",
            actor_name=actor.name,
            actor_role=actor.role,
            actor_id=actor.id,
            visibility="citizen",
        )
    )
    db.session.add(
        GrievanceAuditLog(
            grievance_id=grievance.id,
            action="GRIEVANCE_ESCALATED",
            performed_by={"userId": actor.id, "name": actor.name, "role": actor.role},
            old_value={"status": old_status},
            new_value={"status": "escalated", "priority": "high"},
            reason=note or "Escalated for urgent review",
            system_generated=False,
        )
    )
    db.session.commit()
    return grievance


def reopen_grievance(grievance: Grievance, actor: User, note: str | None = None) -> Grievance:
    """Reopen a grievance for further investigation."""
    old_status = grievance.status
    grievance.status = "reopened"

    db.session.add(
        GrievanceStatusHistory(
            grievance_id=grievance.id,
            status="reopened",
            note=note or "Reopened for further investigation.",
            actor_name=actor.name,
            actor_role=actor.role,
            actor_id=actor.id,
            visibility="citizen",
        )
    )
    db.session.add(
        GrievanceAuditLog(
            grievance_id=grievance.id,
            action="GRIEVANCE_REOPENED",
            performed_by={"userId": actor.id, "name": actor.name, "role": actor.role},
            old_value={"status": old_status},
            new_value={"status": "reopened"},
            reason=note or "Reopened by authorized user",
            system_generated=False,
        )
    )
    db.session.commit()
    return grievance


def submit_feedback(
    grievance: Grievance,
    citizen: User,
    rating: int,
    satisfied: bool | None = None,
    comment: str | None = None,
) -> Grievance:
    """Record citizen feedback and close or reopen the grievance accordingly."""
    if grievance.user_id != citizen.id:
        raise APIError("Only the filing citizen can provide feedback", "FORBIDDEN", 403)

    final_satisfied = (
        satisfied
        if satisfied is not None
        else (True if rating >= 4 else False if rating <= 2 else None)
    )
    old_status = grievance.status
    grievance.feedback = {
        "rating": rating,
        "satisfied": final_satisfied,
        "comment": (comment or "").strip(),
        "submittedAt": datetime.now(timezone.utc).isoformat(),
    }

    if final_satisfied is True:
        grievance.status = "closed"
        db.session.add(
            GrievanceStatusHistory(
                grievance_id=grievance.id,
                status="closed",
                note="Closed after positive citizen feedback.",
                actor_name="Nagrik Setu System",
                actor_role="system",
                visibility="citizen",
            )
        )
    elif final_satisfied is False:
        grievance.status = "reopened"
        db.session.add(
            GrievanceStatusHistory(
                grievance_id=grievance.id,
                status="reopened",
                note="Citizen reopened complaint due to unsatisfactory resolution.",
                actor_name="Nagrik Setu System",
                actor_role="system",
                visibility="citizen",
            )
        )

    db.session.add(
        GrievanceAuditLog(
            grievance_id=grievance.id,
            action="CITIZEN_FEEDBACK_RECEIVED",
            performed_by={"userId": citizen.id, "name": citizen.name, "role": citizen.role},
            old_value={"status": old_status},
            new_value={"rating": rating, "satisfied": final_satisfied, "status": grievance.status},
            reason=f"Citizen submitted rating {rating}/5",
            system_generated=False,
        )
    )
    db.session.commit()
    return grievance


def add_resolution_proof(
    grievance: Grievance,
    actor: User,
    note: str | None,
    files: list[FileStorage],
    base_url: str,
) -> Grievance:
    """Attach resolution proof note and optional images."""
    clean_note = (note or "").strip()
    if not clean_note and not files:
        raise APIError(
            "Resolution note or at least one image is required",
            "VALIDATION_ERROR",
            400,
        )

    uploaded = save_uploaded_images(files, "grievances/resolution", base_url)
    existing = dict(grievance.resolution_proof or {"images": []})
    existing_images = list(existing.get("images") or [])
    existing_images.extend(uploaded)

    grievance.resolution_proof = {
        "images": existing_images,
        "note": clean_note or existing.get("note", ""),
        "uploadedBy": actor.id,
        "uploadedAt": datetime.now(timezone.utc).isoformat(),
    }

    db.session.add(
        GrievanceStatusHistory(
            grievance_id=grievance.id,
            status=grievance.status,
            note="Resolution proof uploaded by officer.",
            actor_name=actor.name,
            actor_role=actor.role,
            actor_id=actor.id,
            visibility="citizen",
        )
    )
    db.session.add(
        GrievanceAuditLog(
            grievance_id=grievance.id,
            action="RESOLUTION_PROOF_UPLOADED",
            performed_by={"userId": actor.id, "name": actor.name, "role": actor.role},
            new_value={"imagesUploaded": len(uploaded)},
            reason="Officer uploaded resolution proof",
            system_generated=False,
        )
    )
    db.session.commit()
    return grievance


def get_stats(user: User) -> dict[str, Any]:
    """Compute real dashboard statistics scoped to the user's role."""
    base_query = Grievance.query
    if user.role == "citizen":
        base_query = base_query.filter(Grievance.user_id == user.id)
    elif user.role == "department" and user.department:
        base_query = base_query.filter(Grievance.department == user.department)

    total = base_query.count()
    submitted = base_query.filter(Grievance.status == "submitted").count()
    in_review = base_query.filter(Grievance.status == "in-review").count()
    in_progress = base_query.filter(Grievance.status == "in-progress").count()
    resolved = base_query.filter(Grievance.status.in_(["resolved", "closed"])).count()
    escalated = base_query.filter(Grievance.status == "escalated").count()
    high_priority = base_query.filter(Grievance.priority == "high").count()
    ai_classified = base_query.filter(Grievance.ai_path == "ai").count()

    items = base_query.all()

    cat_counts: dict[str, int] = {}
    prio_counts: dict[str, int] = {}
    dept_counts: dict[str, dict[str, int]] = {}
    month_counts: dict[str, dict[str, int]] = {}
    six_months_ago = datetime.now(timezone.utc) - timedelta(days=180)

    for g in items:
        cat_counts[g.category] = cat_counts.get(g.category, 0) + 1
        prio_counts[g.priority] = prio_counts.get(g.priority, 0) + 1

        dept = g.department or "Unassigned"
        if dept not in dept_counts:
            dept_counts[dept] = {"total": 0, "resolved": 0}
        dept_counts[dept]["total"] += 1
        if g.status in ("resolved", "closed"):
            dept_counts[dept]["resolved"] += 1

        if g.created_at:
            created = (
                g.created_at
                if g.created_at.tzinfo is not None
                else g.created_at.replace(tzinfo=timezone.utc)
            )
            if created >= six_months_ago:
                ym = created.strftime("%Y-%m")
                if ym not in month_counts:
                    month_counts[ym] = {"count": 0, "resolved": 0}
                month_counts[ym]["count"] += 1
                if g.status in ("resolved", "closed"):
                    month_counts[ym]["resolved"] += 1

    return {
        "total": total,
        "submitted": submitted,
        "inReview": in_review,
        "inProgress": in_progress,
        "resolved": resolved,
        "escalated": escalated,
        "highPriority": high_priority,
        "aiClassified": ai_classified,
        "pendingReview": submitted + in_review,
        "resolutionRate": round((resolved / total) * 100) if total > 0 else 0,
        "categoryStats": [
            {"name": k, "count": v}
            for k, v in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True)
        ],
        "priorityStats": [{"name": k, "count": v} for k, v in prio_counts.items()],
        "monthlyTrends": [
            {"name": k, "count": v["count"], "resolved": v["resolved"]}
            for k, v in sorted(month_counts.items())
        ],
        "departmentStats": [
            {"name": k, "total": v["total"], "resolved": v["resolved"]}
            for k, v in dept_counts.items()
        ],
    }
