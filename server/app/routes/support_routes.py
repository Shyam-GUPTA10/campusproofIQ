"""Support tickets: any signed-in user can raise and follow their own tickets; the platform support team (main_admin)
manages every ticket. Internal notes are never returned to the submitter. Every management action is audited on the
platform chain, so internal support history is not visible in college audit views.
Mount at prefix /api."""
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import get_current_user, require_roles
from ..db import query, query_all, query_one
from ..services.audit import log_audit

router = APIRouter()

STATUSES = ("open", "in_progress", "waiting_for_response", "resolved", "closed")
PRIORITIES = ("Low", "Medium", "High", "Critical")
CATEGORIES = ("Technical", "Integrations", "Account", "Data", "Other")
SUPPORT_ROLES = ("main_admin",)


def _is_support(user: dict) -> bool:
    return user.get("role") in SUPPORT_ROLES


def _audit(user: dict, action: str, ticket_id: int, details: dict) -> None:
    log_audit(action, college_id=None, university_id=user.get("universityId"), actor_id=user["id"], actor_name=user["name"],
              actor_role=user["role"], target_type="support_ticket", target_id=str(ticket_id), details=details)


def _text(body: Dict[str, Any], key: str, min_len: int, max_len: int, label: str) -> str:
    value = str(body.get(key) or "").strip()
    if len(value) < min_len:
        raise HTTPException(status_code=400, detail=f"{label} is required." if min_len <= 1 else f"{label} must be at least {min_len} characters.")
    if len(value) > max_len:
        raise HTTPException(status_code=400, detail=f"{label} must be at most {max_len} characters.")
    return value


TICKET_SELECT = """SELECT t.*, u.name AS submitter_name, u.role AS submitter_role, u.email AS submitter_email,
       c.code AS college_code, c.name AS college_name, a.name AS assignee_name
  FROM support_tickets t
  LEFT JOIN users u ON u.id = t.user_id
  LEFT JOIN colleges c ON c.id = t.college_id
  LEFT JOIN users a ON a.id = t.assigned_to"""


def _ticket_out(row: dict, viewer: dict) -> dict:
    meta = {}
    try:
        meta = json.loads(row.get("metadata_json") or "{}")
    except Exception:
        pass
    out = {
        "id": row["id"], "subject": row["subject"], "description": row.get("description") or meta.get("description") or "",
        "category": row.get("category"), "priority": row.get("priority"), "status": row.get("status") or "open",
        "createdAt": str(row["created_at"]) if row.get("created_at") else None,
        "updatedAt": str(row["updated_at"]) if row.get("updated_at") else None,
        "resolvedAt": str(row["resolved_at"]) if row.get("resolved_at") else None,
        "closedAt": str(row["closed_at"]) if row.get("closed_at") else None,
        "submittedBy": {"id": row.get("user_id"), "name": row.get("submitter_name") or "Unknown user", "role": row.get("submitter_role")},
        "college": {"id": row["college_id"], "code": row.get("college_code"), "name": row.get("college_name")} if row.get("college_id") else None,
        "assignedTo": {"id": row["assigned_to"], "name": row.get("assignee_name")} if row.get("assigned_to") else None,
    }
    if _is_support(viewer):
        out["submittedBy"]["email"] = row.get("submitter_email")
    return out


def _load(ticket_id: int, user: dict) -> dict:
    row = query_one(TICKET_SELECT + " WHERE t.id = $1", [ticket_id])
    if not row or (not _is_support(user) and row.get("user_id") != user["id"]):
        raise HTTPException(status_code=404, detail="Ticket not found.")        # 404, not 403: ids cannot be probed
    return row


@router.get("/support/tickets")
def list_tickets(status: Optional[str] = Query(None), priority: Optional[str] = Query(None), q: Optional[str] = Query(None),
                 assignedTo: Optional[int] = Query(None), collegeId: Optional[int] = Query(None),
                 current_user: dict = Depends(get_current_user)):
    where, params = [], []

    def add(clause, value):
        params.append(value)
        where.append(clause.replace("?", f"${len(params)}"))

    if not _is_support(current_user):
        add("t.user_id = ?", current_user["id"])
    if status:
        if status not in STATUSES:
            raise HTTPException(status_code=400, detail="Unknown status.")
        add("t.status = ?", status)
    if priority:
        if priority not in PRIORITIES:
            raise HTTPException(status_code=400, detail="Unknown priority.")
        add("t.priority = ?", priority)
    if assignedTo is not None and _is_support(current_user):
        add("t.assigned_to = ?", assignedTo)
    if collegeId is not None and _is_support(current_user):
        add("t.college_id = ?", collegeId)
    if q:
        add("LOWER(t.subject) LIKE ?", f"%{q.strip().lower()[:100]}%")
    sql = TICKET_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY t.id DESC LIMIT 500"
    rows = query_all(sql, params)
    counts = {s: 0 for s in STATUSES}
    for r in rows:
        counts[r.get("status") or "open"] = counts.get(r.get("status") or "open", 0) + 1
    return {"tickets": [_ticket_out(r, current_user) for r in rows], "counts": counts,
            "statuses": STATUSES, "priorities": PRIORITIES, "categories": CATEGORIES}


@router.post("/support/tickets", status_code=201)
def create_ticket(body: Dict[str, Any], current_user: dict = Depends(get_current_user)):
    subject = _text(body, "subject", 3, 200, "Subject")
    description = _text(body, "description", 10, 5000, "Description")
    category = body.get("category") or "Technical"
    priority = body.get("priority") or "Medium"
    if category not in CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown category.")
    if priority not in PRIORITIES:
        raise HTTPException(status_code=400, detail="Unknown priority.")
    row = query_one(
        """INSERT INTO support_tickets (college_id, user_id, subject, description, category, priority, status, updated_at)
           VALUES ($1,$2,$3,$4,$5,$6,'open',CURRENT_TIMESTAMP) RETURNING id""",
        [current_user.get("collegeId"), current_user["id"], subject, description, category, priority],
    )
    _audit(current_user, "SUPPORT_TICKET_CREATED", row["id"], {"category": category, "priority": priority, "collegeId": current_user.get("collegeId")})
    return _ticket_out(_load(row["id"], current_user), current_user)


@router.get("/support/tickets/{ticket_id}")
def get_ticket(ticket_id: int, current_user: dict = Depends(get_current_user)):
    row = _load(ticket_id, current_user)
    support = _is_support(current_user)
    messages = query_all(
        "SELECT id, author_id, author_name, author_role, body, is_internal, created_at FROM ticket_messages WHERE ticket_id = $1"
        + ("" if support else " AND is_internal = FALSE") + " ORDER BY id ASC", [ticket_id])
    out = _ticket_out(row, current_user)
    out["messages"] = [{"id": m["id"], "authorId": m["author_id"], "authorName": m["author_name"], "authorRole": m["author_role"],
                        "body": m["body"], "internal": bool(m["is_internal"]), "createdAt": str(m["created_at"]),
                        "fromSupport": m["author_role"] in SUPPORT_ROLES} for m in messages]
    out["canManage"] = support
    if support:
        out["history"] = [
            {"action": h["action"], "actorName": h["actor_name"], "at": h["ts"] or str(h["created_at"]),
             "details": json.loads(h["details_json"] or "{}")}
            for h in query_all(
                "SELECT action, actor_name, ts, created_at, details_json FROM audit_logs WHERE target_type = 'support_ticket' AND target_id = $1 ORDER BY id ASC",
                [str(ticket_id)])
        ]
    return out


@router.post("/support/tickets/{ticket_id}/messages", status_code=201)
def add_message(ticket_id: int, body: Dict[str, Any], current_user: dict = Depends(get_current_user)):
    row = _load(ticket_id, current_user)
    text = _text(body, "body", 1, 5000, "Message")
    internal = bool(body.get("internal"))
    support = _is_support(current_user)
    if internal and not support:
        raise HTTPException(status_code=403, detail="Only the support team can add internal notes.")
    if row.get("status") == "closed":
        raise HTTPException(status_code=409, detail="This ticket is closed. Open a new ticket for further help.")
    query("INSERT INTO ticket_messages (ticket_id, author_id, author_name, author_role, body, is_internal) VALUES ($1,$2,$3,$4,$5,$6)",
          [ticket_id, current_user["id"], current_user["name"], current_user["role"], text, internal])
    new_status = row.get("status")
    if not support and row.get("status") in ("waiting_for_response", "resolved"):
        new_status = "open"                                        # the submitter answered or reopened the issue
    query("UPDATE support_tickets SET updated_at = CURRENT_TIMESTAMP, status = $1 WHERE id = $2", [new_status, ticket_id])
    _audit(current_user, "SUPPORT_TICKET_NOTE_ADDED" if internal else "SUPPORT_TICKET_REPLY", ticket_id,
           {"internal": internal, "length": len(text), "statusAfter": new_status})
    if support and not internal and row.get("user_id") and row["user_id"] != current_user["id"]:
        query("INSERT INTO notifications (user_id, college_id, title, message, category) VALUES ($1,$2,$3,$4,'info')",
              [row["user_id"], row.get("college_id"), f"Support replied: {row['subject'][:80]}", "Open Help & Support to read the reply."])
    return get_ticket(ticket_id, current_user)


@router.patch("/support/tickets/{ticket_id}")
def update_ticket(ticket_id: int, body: Dict[str, Any], current_user: dict = Depends(require_roles(*SUPPORT_ROLES))):
    row = _load(ticket_id, current_user)
    changes, sets, params = {}, [], []

    def set_col(col, value):
        params.append(value)
        sets.append(f"{col} = ${len(params)}")

    if "status" in body and body["status"] != row.get("status"):
        status = body["status"]
        if status not in STATUSES:
            raise HTTPException(status_code=400, detail="Unknown status.")
        set_col("status", status)
        if status == "resolved":
            sets.append("resolved_at = CURRENT_TIMESTAMP")
        if status == "closed":
            sets.append("closed_at = CURRENT_TIMESTAMP")
        if status in ("open", "in_progress", "waiting_for_response"):
            sets.extend(["resolved_at = NULL", "closed_at = NULL"])
        changes["status"] = {"from": row.get("status"), "to": status}
    if "priority" in body and body["priority"] != row.get("priority"):
        if body["priority"] not in PRIORITIES:
            raise HTTPException(status_code=400, detail="Unknown priority.")
        set_col("priority", body["priority"])
        changes["priority"] = {"from": row.get("priority"), "to": body["priority"]}
    if "assignedTo" in body:
        assignee = body["assignedTo"]
        if assignee in ("", None):
            assignee = None
        else:
            try:
                assignee = int(assignee)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="assignedTo must be a user id.")
            target = query_one("SELECT id, role, status FROM users WHERE id = $1", [assignee])
            if not target or target["role"] not in SUPPORT_ROLES or target.get("status") != "active":
                raise HTTPException(status_code=400, detail="Tickets can only be assigned to active support team members.")
        if assignee != row.get("assigned_to"):
            set_col("assigned_to", assignee)
            changes["assignedTo"] = {"from": row.get("assigned_to"), "to": assignee}
    if not changes:
        return get_ticket(ticket_id, current_user)
    sets.append("updated_at = CURRENT_TIMESTAMP")
    params.append(ticket_id)
    query(f"UPDATE support_tickets SET {', '.join(sets)} WHERE id = ${len(params)}", params)
    action = "SUPPORT_TICKET_UPDATED"
    if changes.get("status", {}).get("to") == "resolved":
        action = "SUPPORT_TICKET_RESOLVED"
    elif changes.get("status", {}).get("to") == "closed":
        action = "SUPPORT_TICKET_CLOSED"
    elif set(changes) == {"assignedTo"}:
        action = "SUPPORT_TICKET_ASSIGNED"
    _audit(current_user, action, ticket_id, changes)
    if "status" in changes and row.get("user_id") and row["user_id"] != current_user["id"]:
        label = changes["status"]["to"].replace("_", " ")
        query("INSERT INTO notifications (user_id, college_id, title, message, category) VALUES ($1,$2,$3,$4,'info')",
              [row["user_id"], row.get("college_id"), f"Ticket #{ticket_id} is now {label}", row["subject"][:160]])
    return get_ticket(ticket_id, current_user)


@router.get("/support/assignees")
def list_assignees(current_user: dict = Depends(require_roles(*SUPPORT_ROLES))):
    placeholders = ",".join(f"${i + 1}" for i in range(len(SUPPORT_ROLES)))
    return {"assignees": query_all(f"SELECT id, name, role FROM users WHERE role IN ({placeholders}) AND status = 'active' ORDER BY name",
                                   list(SUPPORT_ROLES))}
