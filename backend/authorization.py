"""Central API access checks; new unclassified routes fail closed for members."""
import secrets
from fastapi import HTTPException, Request
from backend.database import SessionLocal
from backend import models as m
from backend.routers.auth import current_session, check_origin, audit

PUBLIC = {"/api/auth/methods", "/api/auth/login", "/api/auth/oidc/login", "/api/auth/oidc/callback", "/api/health"}
READS = {"GET", "HEAD", "OPTIONS"}


def identifier(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        raise HTTPException(422, "Invalid resource identifier")


def resource_engagement(db, model, value):
    row = db.get(model, identifier(value))
    if not row:
        raise HTTPException(404, "Resource not found")
    if model is m.Engagement:
        return row.id
    if model is m.Note:
        return resource_engagement(db, m.Asset, row.asset_id)
    if model is m.FindingNote:
        return resource_engagement(db, m.Finding, row.finding_id)
    if model is m.Screenshot:
        scopes = {row.engagement_id} if row.engagement_id is not None else set()
        if row.asset_id:
            scopes.add(resource_engagement(db, m.Asset, row.asset_id))
        if row.finding_id:
            scopes.add(resource_engagement(db, m.Finding, row.finding_id))
        if len(scopes) != 1:
            raise HTTPException(409, "Evidence ownership is inconsistent")
        return scopes.pop()
    return row.engagement_id


def check_membership(db, actor, engagement_id, write):
    if actor.is_admin:
        return
    member = db.get(m.EngagementMember, (engagement_id, actor.id))
    if not member:
        raise HTTPException(404, "Resource not found")
    if write and member.role != "editor":
        raise HTTPException(403, "This engagement is read-only")


async def authorize(request: Request):
    path = request.url.path
    if not path.startswith("/api/") or path in PUBLIC:
        yield
        return
    actor_id = None
    action = request.method + " " + getattr(request.scope.get("route"), "path", "/api/unknown")
    try:
        with SessionLocal() as db:
            actor, session = current_session(request, db)
            actor_id = actor.id
            request.state.user_id, request.state.is_admin = actor.id, actor.is_admin
            write = request.method not in READS
            if write:
                check_origin(request)
                if not secrets.compare_digest(request.headers.get("x-csrf-token", ""), session.csrf_token):
                    raise HTTPException(403, "Invalid CSRF token")
            params = request.path_params
            if path.startswith("/api/auth/"):
                # Individual management handlers additionally require administrator access.
                pass
            else:
                admin_only = (path.startswith("/api/code-scanner/") or path == "/api/engagements/import"
                              or path.endswith("/export") or (path == "/api/settings" and write)
                              or (path.startswith("/api/tags") and write) or path.endswith("/wstg/refresh"))
                if admin_only and not actor.is_admin:
                    raise HTTPException(403, "Administrator access required")
                engagement_id = None
                if "engagement_id" in params:
                    engagement_id = resource_engagement(db, m.Engagement, params["engagement_id"])
                mapping = {"asset_id": m.Asset, "finding_id": m.Finding, "credential_id": m.Credential,
                           "screenshot_id": m.Screenshot, "tool_output_id": m.ToolOutput,
                           "scan_id": m.SemgrepScan, "entry_id": m.ScopeEntry, "item_id": m.ChecklistItem, "job_id": m.ScanJob}
                if "note_id" in params:
                    mapping["note_id"] = m.FindingNote if "/finding-notes/" in path else m.EngagementNote if "/engagement-notes/" in path else m.Note
                if "result_id" in params:
                    mapping["result_id"] = m.SemgrepResult if "/semgrep/" in path else m.CodeReviewResult
                for key, model in mapping.items():
                    if key in params:
                        found = resource_engagement(db, model, params[key])
                        if engagement_id is not None and found != engagement_id:
                            raise HTTPException(422, "Resources belong to different engagements")
                        engagement_id = found
                if "context_id" in params:
                    model = {"engagement": m.Engagement, "asset": m.Asset}.get(params.get("context_type"))
                    if not model:
                        raise HTTPException(422, "Invalid chat context")
                    engagement_id = resource_engagement(db, model, params["context_id"])
                if engagement_id is not None:
                    action += f" engagement={engagement_id}"
                    personal_receipt = (request.method == "POST" and path ==
                                       f"/api/chat/{params.get('context_type')}/{params.get('context_id')}/threads/{params.get('thread_id')}/read")
                    check_membership(db, actor, engagement_id, write and not personal_receipt)
                elif not actor.is_admin:
                    allowed = (path in {"/api/engagements", "/api/settings", "/api/tags", "/api/finding-templates", "/api/phases"}
                               or path.startswith("/api/phases/") or path.startswith("/api/guides/wstg/")
                               or path in {"/api/assistant/models", "/api/assistant/chat"})
                    if not allowed:
                        raise HTTPException(403, "Administrator access required")
                # Validate cross-resource links even for administrators to prevent mixed ownership.
                if request.headers.get("content-type", "").startswith("application/json"):
                    try:
                        body = await request.json()
                    except ValueError:
                        raise HTTPException(422, "Invalid JSON")
                    if isinstance(body, dict):
                        links = {"engagement_id": m.Engagement, "asset_id": m.Asset, "parent_asset_id": m.Asset,
                                 "asset_ids": m.Asset, "tool_output_ids": m.ToolOutput, "finding_ids": m.Finding}
                        for key, model in links.items():
                            values = body.get(key)
                            if values is None:
                                continue
                            values = values if isinstance(values, list) else [values]
                            for value in values:
                                linked = resource_engagement(db, model, value)
                                check_membership(db, actor, linked, write)
                                if engagement_id is not None and linked != engagement_id:
                                    raise HTTPException(422, "Linked resource belongs to another engagement")
        yield
    except HTTPException as error:
        if actor_id is not None:
            audit(actor_id, action, "denied" if error.status_code in {401, 403, 404} else "failed")
        raise
    else:
        if request.method not in READS or path.endswith(("/download", "/export", "/file", "/preview", "/share-summary")):
            audit(actor_id, action)
