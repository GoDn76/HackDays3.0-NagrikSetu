"""Grievance, status history, and audit log models."""

from datetime import datetime, timezone

from sqlalchemy import Sequence
from sqlalchemy.dialects.postgresql import JSONB

from app.extensions import db

JSONType = JSONB().with_variant(db.JSON, "sqlite")

ns_tracking_seq = Sequence("ns_tracking_seq", start=1, increment=1, metadata=db.metadata)


def generate_tracking_id(session) -> str:
    """Generate a concurrency-safe tracking ID like NS-2026-0001."""
    year = datetime.now(timezone.utc).year
    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else "postgresql"
    if dialect == "postgresql":
        seq_val = session.scalar(ns_tracking_seq)
    else:
        latest = session.query(db.func.max(Grievance.id)).scalar() or 0
        seq_val = latest + 1
    return f"NS-{year}-{int(seq_val):04d}"


class Grievance(db.Model):
    """Civic grievance / issue report."""

    __tablename__ = "grievances"

    id = db.Column(db.Integer, primary_key=True)
    tracking_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(100), nullable=False, index=True)
    department = db.Column(db.String(100), nullable=True, index=True)
    priority = db.Column(db.String(20), nullable=False, default="medium", index=True)
    status = db.Column(db.String(32), nullable=False, default="submitted", index=True)

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    citizen_name = db.Column(db.String(120), nullable=True)
    citizen_email = db.Column(db.String(255), nullable=True)
    citizen_phone = db.Column(db.String(32), nullable=True)

    location_text = db.Column(db.String(500), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    location_data = db.Column(JSONType, nullable=True)

    evidence_images = db.Column(JSONType, nullable=False, default=list)
    resolution_proof = db.Column(JSONType, nullable=True)

    ai_classification = db.Column(JSONType, nullable=True)
    ai_summary = db.Column(db.Text, nullable=True)
    ai_key_details = db.Column(JSONType, nullable=False, default=list)
    ai_path = db.Column(db.String(20), nullable=False, default="fallback")
    authority_report = db.Column(db.Text, nullable=True)

    feedback = db.Column(JSONType, nullable=True)
    privacy_consent = db.Column(db.Boolean, nullable=False, default=False)
    date_of_incident = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    citizen = db.relationship("User", foreign_keys=[user_id], back_populates="grievances")
    assigned_to = db.relationship("User", foreign_keys=[assigned_to_id])
    status_history = db.relationship(
        "GrievanceStatusHistory",
        back_populates="grievance",
        cascade="all, delete-orphan",
        order_by="GrievanceStatusHistory.created_at.asc()",
    )
    audit_logs = db.relationship(
        "GrievanceAuditLog",
        back_populates="grievance",
        cascade="all, delete-orphan",
        order_by="GrievanceAuditLog.created_at.asc()",
    )

    def to_dict(self, include_internal: bool = False) -> dict:
        """Serialize grievance for citizen/admin responses."""
        visible_history = [
            entry.to_dict()
            for entry in self.status_history
            if include_internal or entry.visibility in ("citizen", "public")
        ]
        data = {
            "id": self.id,
            "trackingId": self.tracking_id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "department": self.department,
            "priority": self.priority,
            "status": self.status,
            "userId": self.user_id,
            "citizen": (
                {
                    "id": self.citizen.id,
                    "name": self.citizen.name,
                    "email": self.citizen.email,
                }
                if self.citizen
                else None
            ),
            "citizenName": self.citizen_name,
            "citizenEmail": self.citizen_email,
            "citizenPhone": self.citizen_phone,
            "location": self.location_data or {"address": self.location_text},
            "latitude": self.latitude,
            "longitude": self.longitude,
            "evidenceImages": self.evidence_images or [],
            "resolutionProof": self.resolution_proof,
            "aiClassification": self.ai_classification,
            "aiSummary": self.ai_summary,
            "aiKeyDetails": self.ai_key_details or [],
            "aiPath": self.ai_path,
            "authorityReport": self.authority_report if include_internal else None,
            "feedback": self.feedback,
            "privacyConsent": self.privacy_consent,
            "dateOfIncident": self.date_of_incident.isoformat() if self.date_of_incident else None,
            "caseHistory": visible_history,
            "timeline": visible_history,
            "createdAt": self.created_at.isoformat() if self.created_at else None,
            "updatedAt": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_internal:
            data["auditTrail"] = [log.to_dict() for log in self.audit_logs]
        return data

    def to_public_dict(self) -> dict:
        """Serialize grievance for unauthenticated public tracking (no PII or internal notes)."""
        public_history = [
            entry.to_dict()
            for entry in self.status_history
            if entry.visibility in ("citizen", "public")
        ]
        return {
            "id": self.id,
            "trackingId": self.tracking_id,
            "title": self.title,
            "category": self.category,
            "department": self.department,
            "priority": self.priority,
            "status": self.status,
            "location": {
                "address": (self.location_data or {}).get("displayAddress")
                or (self.location_data or {}).get("area")
                or self.location_text
            },
            "aiSummary": self.ai_summary,
            "aiPath": self.ai_path,
            "resolutionProof": self.resolution_proof,
            "feedback": self.feedback,
            "caseHistory": public_history,
            "timeline": public_history,
            "createdAt": self.created_at.isoformat() if self.created_at else None,
            "updatedAt": self.updated_at.isoformat() if self.updated_at else None,
        }


class GrievanceStatusHistory(db.Model):
    """Status transition history for a grievance."""

    __tablename__ = "grievance_status_history"

    id = db.Column(db.Integer, primary_key=True)
    grievance_id = db.Column(db.Integer, db.ForeignKey("grievances.id"), nullable=False, index=True)
    status = db.Column(db.String(32), nullable=False)
    note = db.Column(db.Text, nullable=True)
    actor_name = db.Column(db.String(120), nullable=False, default="System")
    actor_role = db.Column(db.String(32), nullable=False, default="system")
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    visibility = db.Column(db.String(20), nullable=False, default="citizen")
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    grievance = db.relationship("Grievance", back_populates="status_history")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "note": self.note,
            "actor": {"name": self.actor_name, "role": self.actor_role},
            "visibility": self.visibility,
            "timestamp": self.created_at.isoformat() if self.created_at else None,
        }


class GrievanceAuditLog(db.Model):
    """Internal audit log for administrative/system actions (never exposed publicly)."""

    __tablename__ = "grievance_audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    grievance_id = db.Column(db.Integer, db.ForeignKey("grievances.id"), nullable=False, index=True)
    action = db.Column(db.String(100), nullable=False)
    performed_by = db.Column(JSONType, nullable=True)
    old_value = db.Column(JSONType, nullable=True)
    new_value = db.Column(JSONType, nullable=True)
    reason = db.Column(db.Text, nullable=True)
    system_generated = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    grievance = db.relationship("Grievance", back_populates="audit_logs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "action": self.action,
            "performedBy": self.performed_by,
            "oldValue": self.old_value,
            "newValue": self.new_value,
            "reason": self.reason,
            "systemGenerated": self.system_generated,
            "timestamp": self.created_at.isoformat() if self.created_at else None,
        }
