"""Deterministic keyword-based fallback rules when Gemini is unavailable."""

import re
from typing import Any

DEPARTMENT_KEYWORDS: dict[str, dict[str, Any]] = {
    "Public Works": {
        "category": "Public Infrastructure",
        "keywords": [
            "road",
            "sadak",
            "pothole",
            "gaddha",
            "bridge",
            "footpath",
            "sidewalk",
            "pavement",
            "crack",
            "overpass",
            "highway",
            "waterlogging",
        ],
    },
    "Sanitation": {
        "category": "Sanitation & Waste",
        "keywords": [
            "kachra",
            "garbage",
            "waste",
            "gandagi",
            "drain",
            "nala",
            "sewage",
            "cleaning",
            "trash",
            "dustbin",
            "overflow",
            "smell",
            "mosquito",
        ],
    },
    "Water Authority": {
        "category": "Water Supply",
        "keywords": [
            "pani",
            "water",
            "pipeline",
            "pipe",
            "tap",
            "leak",
            "leakage",
            "contaminated",
            "no water",
            "water pressure",
            "flooding",
        ],
    },
    "Electricity Board": {
        "category": "Electricity",
        "keywords": [
            "bijli",
            "electricity",
            "power",
            "wire",
            "pole",
            "spark",
            "sparking",
            "current",
            "transformer",
            "streetlight",
            "light",
            "outage",
            "blackout",
            "shock",
        ],
    },
    "Municipal Safety": {
        "category": "Public Safety",
        "keywords": [
            "fire",
            "accident",
            "danger",
            "injury",
            "collapse",
            "open manhole",
            "manhole",
            "hazard",
            "unsafe",
            "emergency",
        ],
    },
}

HIGH_PRIORITY_KEYWORDS = {
    "urgent",
    "emergency",
    "danger",
    "hazard",
    "collapse",
    "accident",
    "injury",
    "fire",
    "flood",
    "critical",
    "severe",
    "immediate",
    "exposed wire",
    "open manhole",
    "sparking",
    "shock",
}

MEDIUM_PRIORITY_KEYWORDS = {
    "broken",
    "damaged",
    "not working",
    "leaking",
    "leakage",
    "overflow",
    "blocked",
    "weeks",
    "recurring",
}

OUT_OF_SCOPE_KEYWORDS = {
    "homework",
    "equation",
    "math",
    "python",
    "javascript",
    "java",
    "joke",
    "poem",
    "movie",
    "song",
    "cricket",
    "recipe",
    "weather",
}


def fallback_classify(
    title: str, description: str, location_text: str | None = None
) -> dict[str, Any]:
    """Classify a grievance using keyword matching when Gemini is unavailable."""
    combined = f"{title} {description}".lower()
    best_dept = "Manual Review Desk"
    best_category = "Other"
    best_hits: list[str] = []

    for dept, cfg in DEPARTMENT_KEYWORDS.items():
        hits = [kw for kw in cfg["keywords"] if kw in combined]
        if len(hits) > len(best_hits):
            best_hits = hits
            best_dept = dept
            best_category = cfg["category"]

    if any(kw in combined for kw in HIGH_PRIORITY_KEYWORDS):
        priority = "high"
    elif any(kw in combined for kw in MEDIUM_PRIORITY_KEYWORDS) or len(best_hits) >= 2:
        priority = "medium"
    else:
        priority = "low"

    confidence = min(35 + len(best_hits) * 18, 88) if best_hits else 25
    band = "High" if confidence >= 65 else "Medium" if confidence >= 40 else "Low"
    needs_review = confidence < 65 or best_dept == "Manual Review Desk"

    key_details: list[str] = []
    if best_hits:
        key_details.append(f"Matched civic terms: {', '.join(best_hits[:4])}")
    if location_text:
        key_details.append(f"Location: {location_text[:100]}")
    key_details.append(f"Assessed priority: {priority}")

    summary = description.strip()
    if len(summary) > 180:
        summary = summary[:177].rstrip() + "..."

    return {
        "category": best_category,
        "suggestedDepartment": best_dept,
        "priority": priority,
        "confidence": confidence,
        "confidenceBand": band,
        "requiresHumanReview": needs_review,
        "detectedLanguage": "English/Hinglish",
        "reason": (
            f"Keyword rules matched {', '.join(best_hits[:3])} for {best_dept}."
            if best_hits
            else "Insufficient civic keywords; routed to Manual Review Desk."
        ),
        "summary": summary or title.strip(),
        "keyDetails": key_details,
        "aiPath": "fallback",
    }


def fallback_check_duplicate(
    title: str, description: str, candidates: list[dict[str, Any]]
) -> dict[str, Any]:
    """Compare token overlap against recent open grievances."""
    tokens = {w for w in re.findall(r"[a-z0-9]{4,}", f"{title} {description}".lower())}
    if not tokens:
        return {"isDuplicate": False, "similarity": 0, "aiPath": "fallback"}

    best_match = None
    best_sim = 0
    for item in candidates:
        existing_tokens = {
            w
            for w in re.findall(
                r"[a-z0-9]{4,}", f"{item.get('title', '')} {item.get('description', '')}".lower()
            )
        }
        if not existing_tokens:
            continue
        overlap = len(tokens & existing_tokens)
        sim = round((overlap / max(len(tokens), 1)) * 100)
        if sim > best_sim:
            best_sim = sim
            best_match = item

    if best_match and best_sim >= 55:
        return {
            "isDuplicate": True,
            "similarity": min(best_sim, 99),
            "reason": f"High keyword overlap ({min(best_sim, 99)}%) with open report {best_match['trackingId']}.",
            "existingGrievance": {
                "trackingId": best_match["trackingId"],
                "title": best_match["title"],
                "status": best_match["status"],
                "category": best_match.get("category"),
            },
            "aiPath": "fallback",
        }

    return {"isDuplicate": False, "similarity": best_sim, "aiPath": "fallback"}


def fallback_draft_complaint(text: str) -> dict[str, Any]:
    """Format rough text into a clean formal complaint without Gemini."""
    cleaned = " ".join(text.strip().split())
    classified = fallback_classify(cleaned[:80], cleaned)
    title_seed = cleaned[:72].rstrip("., ")
    return {
        "formalTitle": (
            title_seed[:1].upper() + title_seed[1:] if title_seed else "Civic Issue Report"
        ),
        "formalDescription": (
            f"Respected Sir/Madam,\n\nI would like to report the following civic issue: {cleaned}\n\n"
            f"Kindly inspect the matter and arrange timely resolution through the "
            f"{classified['suggestedDepartment']}."
        ),
        "suggestedCategory": classified["category"],
        "suggestedDepartment": classified["suggestedDepartment"],
        "languageDetected": "Unknown (fallback rules)",
        "aiPath": "fallback",
    }


def fallback_authority_report(grievance_data: dict[str, Any], context: str = "") -> dict[str, Any]:
    """Generate a structured authority report without Gemini."""
    tracking_id = grievance_data.get("trackingId", "N/A")
    title = grievance_data.get("title", "")
    category = grievance_data.get("category", "Other")
    department = grievance_data.get("department") or "Manual Review Desk"
    priority = str(grievance_data.get("priority", "medium")).upper()
    location = grievance_data.get("locationText") or "Not specified"
    summary = grievance_data.get("aiSummary") or grievance_data.get("description", "")[:220]
    action = context.strip() or f"Dispatch {department} inspection team for field verification."

    report = (
        f"AUTHORITY ACTION BRIEF — {tracking_id}\n"
        f"Title: {title}\n"
        f"Department: {department} | Category: {category} | Priority: {priority}\n"
        f"Location: {location}\n"
        f"Summary: {summary}\n"
        f"Recommended Action: {action}"
    )
    return {
        "report": report,
        "summary": summary,
        "recommendedAction": action,
        "aiPath": "fallback",
    }


def fallback_chat_reply(message: str) -> dict[str, Any]:
    """Provide scoped civic help or refuse out-of-scope queries when Gemini is unavailable."""
    lower = message.lower().strip()
    if any(kw in lower for kw in OUT_OF_SCOPE_KEYWORDS):
        return {
            "reply": (
                "I am Nagrik Setu Assistant and can only help with civic issue reporting, "
                "tracking complaints, and understanding department routing."
            ),
            "outOfScope": True,
            "suggestedAction": {"label": "Report an Issue", "path": "/grievance/new"},
            "aiPath": "fallback",
        }

    if "track" in lower or "ns-" in lower or "status" in lower:
        return {
            "reply": (
                "You can track any complaint on the Track page using your Tracking ID "
                "(format: NS-YYYY-XXXX, for example NS-2026-0001)."
            ),
            "outOfScope": False,
            "suggestedAction": {"label": "Track Complaint", "path": "/track"},
            "aiPath": "fallback",
        }

    return {
        "reply": (
            "To report a civic issue (roads, garbage, water leakage, or streetlights), "
            "open Report Issue, describe the problem and location, review the AI routing suggestion, and submit."
        ),
        "outOfScope": False,
        "suggestedAction": {"label": "Report an Issue", "path": "/grievance/new"},
        "aiPath": "fallback",
    }
