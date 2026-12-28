import base64
import json
import hashlib
import secrets
from datetime import datetime, timezone
from uuid import uuid4
from urllib.parse import urlsplit

import bleach
import mimetypes
from pathlib import Path
from typing import Optional, Literal

import markdown as mdlib
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session, selectinload

from backend.database import get_db
from backend.data_paths import REPORT_DIR, UPLOAD_DIR
from backend.models import Engagement, Scope, ScopeEntry, Finding, ChecklistItem, Asset, ReportRevision, EngagementMember, ReportReview, AuthUser, Screenshot, EngagementNote

router = APIRouter(tags=["reports"])

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = BASE_DIR / "templates"

SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, "Info": 4}


def _markdown_to_html(text) -> Markup:
    """Render stored finding/scope text (Markdown) to HTML for PDF/HTML reports."""
    if text is None:
        return Markup("")
    s = str(text).strip()
    if not s:
        return Markup("")
    html = mdlib.markdown(
        s,
        extensions=["extra", "nl2br", "sane_lists"],
        output_format="html",
    )
    return Markup(bleach.clean(
        html, tags=set(bleach.sanitizer.ALLOWED_TAGS) | {
            "p", "br", "pre", "h1", "h2", "h3", "h4", "hr", "table",
            "thead", "tbody", "tr", "th", "td", "span", "del",
        }, attributes={"a": ["href", "title"]}, protocols={"https", "http", "mailto"},
        strip=True,
    ))


_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}


def _embed_screenshots(screenshots) -> list:
    """Convert Screenshot ORM objects → list of embed dicts for templates."""
    result = []
    for s in screenshots:
        if isinstance(s, dict):
            result.append(s)
            continue
        path = Path(s.file_path).resolve()
        if not path.is_relative_to(UPLOAD_DIR.resolve()):
            raise HTTPException(409, "Evidence is outside the upload directory")
        ext = path.suffix.lower()
        is_image = ext in _IMAGE_EXTS
        is_pdf = ext == ".pdf"
        data_uri = None
        from backend.routers.screenshots import verified_bytes
        raw = verified_bytes(s)
        if raw is not None and getattr(s, "sha256", None) and hashlib.sha256(raw).hexdigest() != s.sha256:
            raise HTTPException(409, "Evidence integrity check failed")
        missing = raw is None
        if is_image and raw is not None:
            mime = mimetypes.guess_type(s.filename)[0] or f"image/{ext.lstrip('.')}"
            data_uri = f"data:{mime};base64,{base64.b64encode(raw).decode()}"
        result.append(
            {
                "id": s.id,
                "original_id": getattr(s, "original_id", None),
                "filename": s.filename,
                "caption": s.caption or "",
                "data_uri": data_uri,
                "is_pdf": is_pdf,
                "missing": missing,
                "sha256": hashlib.sha256(raw).hexdigest() if raw is not None else None,
                "original_base64": base64.b64encode(raw).decode() if raw is not None else None,
                "captured_at": str(getattr(s, "captured_at", None) or s.created_at),
            }
        )
    return result


def _safe_url(value):
    try:
        return value if urlsplit(str(value)).scheme.lower() in {"http", "https", "mailto"} else "#"
    except ValueError:
        return "#"


def _html_env() -> Environment:
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    env.filters["safe_url"] = _safe_url
    env.filters["markdown"] = _markdown_to_html
    env.filters["embed_screenshots"] = _embed_screenshots
    return env


class ReportBranding(BaseModel):
    organization: str = Field(default="RedLedger", max_length=160)
    title: str = Field(default="Penetration Test Report", max_length=160)
    footer: str = Field(default="Confidential", max_length=300)
    accent: str = Field(default="#6366f1", pattern=r"^#[0-9a-fA-F]{6}$")


class ReportGenerate(BaseModel):
    excluded_finding_ids: Optional[list[int]] = None
    template: Literal["technical", "executive"] = "technical"
    audience: Literal["client", "internal"] = "client"
    include_evidence: bool = True
    selected_evidence_ids: Optional[list[int]] = None
    include_internal_notes: bool = False
    branding: ReportBranding = Field(default_factory=ReportBranding)

    @model_validator(mode="after")
    def validate_audience(self):
        if self.audience == "client" and self.include_internal_notes:
            raise ValueError("Internal notes can only be included in internal reports")
        return self


class ReviewCreate(BaseModel):
    decision: Literal["approved", "changes_requested"]
    comment: str = Field(default="", max_length=4000)



def _get_report_data(engagement_id: int, db: Session, excluded_ids: list[int] | None = None) -> dict:
    eng = db.query(Engagement).filter(Engagement.id == engagement_id).first()
    if not eng:
        raise HTTPException(404, "Engagement not found")
    scope = db.query(Scope).filter(Scope.engagement_id == engagement_id).first()
    scope_entries = db.query(ScopeEntry).filter(ScopeEntry.engagement_id == engagement_id).all()
    findings = (
        db.query(Finding)
        .options(
            selectinload(Finding.affected_assets),
            selectinload(Finding.screenshots),
        )
        .filter(Finding.engagement_id == engagement_id)
        .all()
    )
    if excluded_ids:
        findings = [f for f in findings if f.id not in excluded_ids]
    findings.sort(key=lambda f: SEVERITY_ORDER.get(f.severity, 5))
    checklists = db.query(ChecklistItem).filter(ChecklistItem.engagement_id == engagement_id).all()
    applicable = [c for c in checklists if not getattr(c, "is_na", False)]
    total_items = len(applicable)
    checked_items = sum(1 for c in applicable if c.is_checked)
    severity_counts: dict = {}
    for f in findings:
        severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1
    return dict(
        engagement=eng,
        scope=scope,
        scope_entries=scope_entries,
        findings=findings,
        severity_counts=severity_counts,
        total_checklist=total_items,
        checked_checklist=checked_items,
    )


def _render_html(engagement_id: int, db: Session, excluded_ids: list[int] | None = None) -> str:
    data = _get_report_data(engagement_id, db, excluded_ids=excluded_ids)
    env = _html_env()
    template = env.get_template("report_template.html")
    return template.render(**data)


def _generate_markdown(engagement_id: int, db: Session, excluded_ids: list[int] | None = None) -> str:
    data = _get_report_data(engagement_id, db, excluded_ids=excluded_ids)
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)))
    try:
        template = env.get_template("report_template.md")
    except Exception:
        template = env.from_string(_DEFAULT_TEMPLATE)
    return template.render(**data)


def _pdf_from_html(html: str) -> bytes:
    from weasyprint import HTML
    try:
        from weasyprint.urls import URLFetcher
    except ImportError:
        from weasyprint import default_url_fetcher

        def embedded_only(url, *args, **kwargs):
            if not url.startswith("data:image/"):
                raise ValueError("Report resource must be an embedded image")
            return default_url_fetcher(url, *args, **kwargs)
        fetcher = embedded_only
    else:
        fetcher = URLFetcher(allowed_protocols={"data"}, allow_redirects=False)
    return HTML(string=html, url_fetcher=fetcher).write_pdf()


def _revision(engagement_id: int, revision_id: str | None, db: Session):
    if not db.get(Engagement, engagement_id):
        raise HTTPException(404, "Engagement not found")
    query = db.query(ReportRevision).filter(ReportRevision.engagement_id == engagement_id)
    if revision_id:
        query = query.filter(ReportRevision.id == revision_id)
    revision = query.order_by(ReportRevision.created_at.desc(), ReportRevision.id.desc()).first()
    if not revision:
        raise HTTPException(404, "Report revision not found. Generate a report first.")
    return revision


def _snapshot(engagement_id, excluded, db, options=None):
    options = options or ReportGenerate()
    # Python's SQLite legacy transaction mode does not BEGIN for SELECTs.
    # Explicitly begin so the related queries observe one database revision.
    connection = db.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN")
    data = _get_report_data(engagement_id, db, excluded_ids=excluded)
    valid_ids = {fid for (fid,) in db.query(Finding.id).filter(Finding.engagement_id == engagement_id)}
    if not set(excluded) <= valid_ids:
        raise HTTPException(422, "Excluded finding does not belong to this engagement")

    def columns(obj):
        return {c.name: getattr(obj, c.name) for c in obj.__table__.columns} if obj else None

    data["engagement"] = columns(data["engagement"])
    data["scope"] = columns(data["scope"])
    data["scope_entries"] = [columns(e) for e in data["scope_entries"]]
    from backend.routers.screenshots import finding_evidence as evidence_for_finding
    finding_evidence = {finding.id: evidence_for_finding(db, finding.id) for finding in data["findings"]}
    available = {e.id: e for rows in finding_evidence.values() for e in rows}
    derivatives = db.query(Screenshot).filter(Screenshot.original_id.in_({e.original_id or e.id for e in available.values()}), Screenshot.archived == False, Screenshot.engagement_id == engagement_id).all() if available else []
    for evidence in derivatives:
        available[evidence.id] = evidence
    selected = set(options.selected_evidence_ids) if options.selected_evidence_ids is not None else None
    if selected is not None and not selected <= available.keys():
        raise HTTPException(422, "Selected evidence must be active and linked to an included finding")
    findings = []
    for finding in data["findings"]:
        item = columns(finding)
        item["affected_assets"] = [columns(a) for a in finding.affected_assets]
        evidence = finding_evidence[finding.id]
        evidence = {e.id: e for e in evidence + [e for e in derivatives if e.original_id in {v.original_id or v.id for v in evidence}]}
        if selected is not None:
            evidence = {key: value for key, value in evidence.items() if key in selected}
        elif options.audience == "client":
            # One reviewed derivative per lineage: older partial redactions must
            # never accompany a newer, more fully redacted copy by default.
            latest = {}
            for candidate in sorted(evidence.values(), key=lambda e: e.id):
                latest[candidate.original_id or candidate.id] = candidate
            evidence = {e.id: e for e in latest.values()}
        item["screenshots"] = _embed_screenshots(evidence.values()) if options.include_evidence else []
        item["internal_notes"] = [{"body": note.body, "created_at": note.created_at} for note in finding.notes] if options.include_internal_notes else []
        # Executive reports intentionally omit technical descriptions and references.
        if options.template == "executive":
            item["description"] = ""
            item["references"] = ""
            item["cvss_vector"] = ""

        if any(evidence["missing"] for evidence in item["screenshots"]):
            raise HTTPException(409, "Evidence is missing; restore it before generating a report")
        findings.append(item)
    data["findings"] = findings
    data["revision_id"] = str(uuid4())
    data["generated_at"] = datetime.now(timezone.utc).isoformat()
    data["excluded_finding_ids"] = sorted(set(excluded))
    data["selected_finding_ids"] = [f["id"] for f in findings]
    data["schema_version"] = 2
    data["options"] = options.model_dump()
    data["creator_id"] = db.info.get("user_id")
    data["internal_notes"] = [{"body": n.body, "created_at": n.created_at} for n in db.query(EngagementNote).filter_by(engagement_id=engagement_id).all()] if options.include_internal_notes else []
    data["selected_evidence_ids"] = sorted({e["id"] for f in findings for e in f["screenshots"]})
    return data


@router.post("/engagements/{engagement_id}/report")
def generate_report(engagement_id: int, body: ReportGenerate = ReportGenerate(), db: Session = Depends(get_db)):
    if not db.info.get("is_admin"):
        member = db.get(EngagementMember, (engagement_id, db.info.get("user_id")))
        if not member or member.role != "editor":
            raise HTTPException(403, "An editor must generate the report before it can be previewed")
    data = _snapshot(engagement_id, body.excluded_finding_ids or [], db, body)
    db.rollback()  # Release the read snapshot before rendering; data is detached.
    html = _html_env().get_template("report_template.html").render(**data)
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)))
    markdown = env.get_template("report_template.md").render(**data)
    pdf = _pdf_from_html(html)
    revision = ReportRevision(
        id=data["revision_id"], engagement_id=engagement_id,
        snapshot_json=json.dumps(data, default=str), markdown=markdown, html=html, pdf=pdf,
    )
    db.add(revision)
    db.commit()
    return {"message": "Report generated", "formats": ["md", "html", "pdf"],
            "revision_id": revision.id, "generated_at": data["generated_at"]}


def _review_dict(review):
    return {"id": review.id, "reviewer_id": review.reviewer_id, "reviewer_name": review.reviewer_name,
            "decision": review.decision, "comment": review.comment, "created_at": review.created_at.isoformat()}


@router.get("/engagements/{engagement_id}/report/revisions")
def list_revisions(engagement_id: int, db: Session = Depends(get_db)):
    rows = db.query(ReportRevision).filter_by(engagement_id=engagement_id).order_by(ReportRevision.created_at.desc(), ReportRevision.id.desc()).all()
    reviews = db.query(ReportReview).filter(ReportReview.revision_id.in_([r.id for r in rows])).order_by(ReportReview.id).all() if rows else []
    result = []
    for revision in rows:
        snapshot = json.loads(revision.snapshot_json)
        result.append({"revision_id": revision.id, "generated_at": snapshot.get("generated_at"),
                       "creator_id": snapshot.get("creator_id"), "options": snapshot.get("options", ReportGenerate().model_dump()),
                       "selected_finding_ids": snapshot.get("selected_finding_ids", []),
                       "excluded_finding_ids": snapshot.get("excluded_finding_ids", []),
                       "selected_evidence_ids": snapshot.get("selected_evidence_ids", []),
                       "reviews": [_review_dict(r) for r in reviews if r.revision_id == revision.id]})
    return result


@router.post("/engagements/{engagement_id}/report/revisions/{revision_id}/reviews", status_code=201)
def review_revision(engagement_id: int, revision_id: str, body: ReviewCreate, db: Session = Depends(get_db)):
    revision = _revision(engagement_id, revision_id, db)
    snapshot = json.loads(revision.snapshot_json)
    creator = snapshot.get("creator_id")
    if creator is None:
        raise HTTPException(409, "Legacy revision has no recorded author; generate a new revision for review")
    if creator == db.info.get("user_id"):
        raise HTTPException(409, "A different editor must review this revision")
    actor = db.get(AuthUser, db.info.get("user_id"))
    review = ReportReview(revision_id=revision.id, reviewer_id=actor.id, reviewer_name=actor.username,
                          decision=body.decision, comment=body.comment)
    db.add(review)
    db.commit()
    return _review_dict(review)


@router.post("/engagements/{engagement_id}/report/readiness")
def report_readiness(engagement_id: int, body: ReportGenerate, db: Session = Depends(get_db)):
    data = _get_report_data(engagement_id, db, body.excluded_finding_ids)
    all_ids = {fid for (fid,) in db.query(Finding.id).filter_by(engagement_id=engagement_id)}
    if not set(body.excluded_finding_ids or []) <= all_ids:
        raise HTTPException(422, "Excluded finding does not belong to this engagement")
    checks = []
    def check(key, label, passed, blocking=False):
        checks.append({"key": key, "label": label, "passed": bool(passed), "blocking": blocking})
    check("scope", "Scope is defined", data["scope"] and data["scope"].in_scope or data["scope_entries"])
    check("client", "Client is recorded", data["engagement"].client_name)
    check("findings", "Selected findings have description, impact and remediation", all(f.description and f.impact and f.remediation for f in data["findings"]))
    check("status", "Selected findings are no longer drafts", all(f.status != "draft" for f in data["findings"]))
    try:
        _snapshot(engagement_id, body.excluded_finding_ids or [], db, body)
        check("evidence", "Selected evidence is available and passes integrity checks", True, True)
    except HTTPException as error:
        if error.status_code != 409:
            raise
        check("evidence", error.detail, False, True)
    return {"ready": all(c["passed"] for c in checks), "can_generate": all(c["passed"] for c in checks if c["blocking"]),
            "selected_findings": len(data["findings"]), "checks": checks,
            "notice": "Review all selected text and evidence for sensitive content before delivery. Empty reports are supported."}


@router.get("/engagements/{engagement_id}/report/preview")
def preview_report(
    engagement_id: int,
    request: Request,
    excluded_ids: str = Query(""),
    revision_id: str | None = None,
    db: Session = Depends(get_db),
):
    def authorize_generation():
        # Legacy GET previews may create a revision, so they need the same
        # CSRF boundary as POST even though stored previews remain pure reads.
        from backend.routers.auth import current_session, check_origin
        check_origin(request)
        _, session = current_session(request, db)
        if not secrets.compare_digest(request.headers.get("x-csrf-token", ""), session.csrf_token):
            raise HTTPException(403, "Generating a preview requires a valid CSRF token")

    if revision_id:
        html = _revision(engagement_id, revision_id, db).html
    elif excluded_ids:
        # Legacy callers receive a saved revision too, never an untracked live render.
        try:
            excluded = [int(x) for x in excluded_ids.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(422, "excluded_ids must be comma-separated integers")
        authorize_generation()
        created = generate_report(engagement_id, ReportGenerate(excluded_finding_ids=excluded), db)
        html = _revision(engagement_id, created["revision_id"], db).html
    else:
        try:
            html = _revision(engagement_id, None, db).html
        except HTTPException as error:
            if error.status_code != 404:
                raise
            authorize_generation()
            created = generate_report(engagement_id, ReportGenerate(), db)
            html = _revision(engagement_id, created["revision_id"], db).html
    return Response(content=html, media_type="text/html", headers={
        "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/engagements/{engagement_id}/report/download")
def download_report(
    engagement_id: int,
    format: str = Query("md"),
    revision_id: str | None = None,
    db: Session = Depends(get_db),
):
    if format not in {"md", "html", "pdf"}:
        raise HTTPException(400, "Unsupported format")
    try:
        revision = _revision(engagement_id, revision_id, db)
    except HTTPException as error:
        # Preserve existing Markdown artifacts without inventing other formats.
        path = REPORT_DIR / f"engagement_{engagement_id}_report.md"
        if error.status_code == 404 and not revision_id and format == "md" and db.get(Engagement, engagement_id) and path.is_file():
            return FileResponse(path, filename=path.name, media_type="text/markdown")
        raise
    content = {"md": revision.markdown, "html": revision.html, "pdf": revision.pdf}[format]
    media_type = {"md": "text/markdown", "html": "text/html", "pdf": "application/pdf"}[format]
    return Response(content=content, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="engagement_{engagement_id}_{revision.id}.{format}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'",
    })


_SINGLE_FINDING_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{ f.severity }} — {{ f.title }}</title>
<style>
  :root {
    --accent: #6366f1;
    --critical: #dc2626; --high: #f97316; --medium: #eab308; --low: #22c55e; --info: #94a3b8;
    --text: #1e293b; --muted: #64748b; --border: #e2e8f0; --bg: #ffffff; --card: #f8fafc;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; font-size: 14px; line-height: 1.6; color: var(--text); background: var(--bg); max-width: 860px; margin: 0 auto; padding: 40px 48px; }
  .cover { padding: 48px 0 36px; border-bottom: 3px solid var(--accent); margin-bottom: 36px; }
  .cover h1 { font-size: 1.7rem; font-weight: 700; margin-bottom: 10px; }
  .meta-row { display: flex; flex-wrap: wrap; gap: 24px; margin-top: 20px; }
  .meta-item label { display: block; font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); font-weight: 600; margin-bottom: 2px; }
  .meta-item span { font-size: 13px; font-weight: 500; }
  .badge { display: inline-block; padding: 3px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; }
  .badge-critical { background: #fef2f2; color: var(--critical); }
  .badge-high     { background: #fff7ed; color: var(--high); }
  .badge-medium   { background: #fefce8; color: #a16207; }
  .badge-low      { background: #f0fdf4; color: #15803d; }
  .badge-info     { background: #f1f5f9; color: var(--muted); }
  .status-badge { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 11px; font-weight: 600; background: rgba(99,102,241,.1); color: var(--accent); }
  h2 { font-size: 1.1rem; font-weight: 700; margin: 32px 0 12px; padding-bottom: 6px; border-bottom: 2px solid var(--border); }
  h3 { font-size: .95rem; font-weight: 600; margin: 20px 0 8px; }
  .rich-text p { margin: 0 0 10px; }
  .rich-text p:last-child { margin-bottom: 0; }
  .rich-text ul, .rich-text ol { margin: 8px 0 10px 22px; }
  .rich-text li { margin-bottom: 4px; }
  .rich-text h1,.rich-text h2,.rich-text h3,.rich-text h4 { margin: 14px 0 8px; font-weight: 600; border: none; padding: 0; }
  .rich-text code { font-family: ui-monospace, Menlo, monospace; font-size: 12px; background: #f1f5f9; padding: 2px 6px; border-radius: 4px; }
  .rich-text pre { background: #0f172a; color: #e2e8f0; padding: 12px 14px; border-radius: 8px; overflow-x: auto; font-size: 12px; margin: 10px 0; }
  .rich-text pre code { background: transparent; padding: 0; color: inherit; }
  .rich-text blockquote { margin: 10px 0; padding: 8px 14px; border-left: 3px solid var(--accent); background: var(--card); color: var(--muted); }
  .rich-text a { color: var(--accent); word-break: break-all; }
  .tag { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px; background: rgba(99,102,241,.1); color: var(--accent); margin-right: 4px; }
  .section-card { border: 1px solid var(--border); border-radius: 10px; padding: 20px 22px; margin-bottom: 20px; }
  .ref-link { display: block; font-family: ui-monospace, monospace; font-size: 12px; color: var(--accent); word-break: break-all; margin-bottom: 4px; }
  .evidence-grid { display: flex; flex-direction: column; gap: 16px; margin-top: 8px; }
  .evidence-item { border: 1px solid var(--border); border-radius: 8px; overflow: hidden; page-break-inside: avoid; }
  .evidence-item img { display: block; max-width: 100%; height: auto; }
  .evidence-caption { font-size: 12px; color: var(--muted); padding: 6px 10px; background: #f8fafc; border-top: 1px solid var(--border); }
  .evidence-pdf { padding: 10px 14px; font-size: 13px; background: #f8fafc; color: var(--muted); }
  .evidence-missing { padding: 10px 14px; font-size: 12px; color: #f97316; background: #fff7ed; }
  @media print { body { padding: 20px 28px; } }
  @page { margin: 20mm 18mm; }
</style>
</head>
<body>
<div class="cover">
  <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-bottom:6px;">
    <span class="badge badge-{{ f.severity | lower }}">{{ f.severity }}</span>
    <span class="status-badge">{{ f.status | capitalize }}</span>
  </div>
  <h1>{{ f.title }}</h1>
  <div class="meta-row">
    {% if f.cvss_score is not none %}
    <div class="meta-item"><label>CVSS Score</label><span>{{ f.cvss_score }}</span></div>
    {% endif %}
    {% if f.cvss_vector %}
    <div class="meta-item"><label>CVSS Vector</label><span style="font-family:monospace;font-size:12px;">{{ f.cvss_vector }}</span></div>
    {% endif %}
    {% if f.phase %}
    <div class="meta-item"><label>Phase</label><span>{{ f.phase }}</span></div>
    {% endif %}
    {% if f.engagement_name %}
    <div class="meta-item"><label>Engagement</label><span>{{ f.engagement_name }}</span></div>
    {% endif %}
    {% if f.affected_assets %}
    <div class="meta-item"><label>Affected Assets</label><span>{{ f.affected_assets | map(attribute='name') | join(', ') }}</span></div>
    {% endif %}
  </div>
</div>

{% if f.description %}
<div class="section-card">
  <h2>Description</h2>
  <div class="rich-text">{{ f.description | markdown }}</div>
</div>
{% endif %}

{% if f.impact %}
<div class="section-card">
  <h2>Impact</h2>
  <div class="rich-text">{{ f.impact | markdown }}</div>
</div>
{% endif %}

{% if f.remediation %}
<div class="section-card">
  <h2>Remediation</h2>
  <div class="rich-text">{{ f.remediation | markdown }}</div>
</div>
{% endif %}

{% if f.references and f.references.strip() %}
<div class="section-card">
  <h2>References</h2>
  {% for line in f.references.strip().splitlines() %}
  {% if line.strip() %}<a class="ref-link" href="{{ line.strip() | safe_url }}" target="_blank" rel="noopener noreferrer">{{ line.strip() }}</a>{% endif %}
  {% endfor %}
</div>
{% endif %}

{% set embeds = f.screenshots | embed_screenshots %}
{% if embeds %}
<div class="section-card">
  <h2>Evidence</h2>
  <div class="evidence-grid">
    {% for e in embeds %}
    <div class="evidence-item">
      {% if e.data_uri %}
      <img src="{{ e.data_uri }}" alt="{{ e.filename }}" />
      {% elif e.is_pdf %}
      <div class="evidence-pdf">📎 {{ e.filename }} (PDF attachment)</div>
      {% elif e.missing %}
      <div class="evidence-missing">⚠ {{ e.filename }} — file not found on disk</div>
      {% endif %}
      {% if e.caption %}<div class="evidence-caption">{{ e.caption }}</div>{% endif %}
    </div>
    {% endfor %}
  </div>
</div>
{% endif %}

{% if f.tags %}
<div style="margin-top:8px;">
  {% for t in f.tags %}<span class="tag">{{ t.name }}</span>{% endfor %}
</div>
{% endif %}

</body>
</html>
"""


def _render_single_finding_html(finding_id: int, db: Session) -> tuple[str, str]:
    """Returns (html_string, safe_title)."""
    f = (
        db.query(Finding)
        .options(
            selectinload(Finding.affected_assets),
            selectinload(Finding.tags),
            selectinload(Finding.screenshots),
        )
        .filter(Finding.id == finding_id)
        .first()
    )
    if not f:
        raise HTTPException(404, "Finding not found")
    eng = db.query(Engagement).filter(Engagement.id == f.engagement_id).first()
    f.engagement_name = eng.name if eng else None
    env = _html_env()
    template = env.from_string(_SINGLE_FINDING_TEMPLATE)
    html = template.render(f=f)
    safe_title = "".join(c if c.isalnum() or c in "-_" else "_" for c in f.title)[:60]
    return html, safe_title


@router.get("/findings/{finding_id}/report/download")
def download_finding_report(
    finding_id: int,
    format: str = Query("html"),
    db: Session = Depends(get_db),
):
    if format == "html":
        html, safe_title = _render_single_finding_html(finding_id, db)
        return Response(
            content=html,
            media_type="text/html",
            headers={"Content-Disposition": f'attachment; filename="finding_{safe_title}.html"'},
        )

    if format == "pdf":
        try:
            import weasyprint
        except ImportError:
            raise HTTPException(500, "weasyprint not installed — PDF export unavailable")
        html, safe_title = _render_single_finding_html(finding_id, db)
        pdf_bytes = _pdf_from_html(html)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="finding_{safe_title}.pdf"'},
        )

    raise HTTPException(400, f"Unsupported format: {format}")


_DEFAULT_TEMPLATE = """# Penetration Test Report — {{ engagement.name }}

**Client:** {{ engagement.client_name or 'N/A' }}
**Date:** {{ engagement.start_date or 'N/A' }} — {{ engagement.end_date or 'N/A' }}
**Status:** {{ engagement.status }}

---

## Executive Summary

This engagement identified **{{ findings|length }}** finding(s):
{% for sev, count in severity_counts.items() %}- {{ sev }}: {{ count }}
{% endfor %}

Methodology completion: {{ checked_checklist }}/{{ total_checklist }} checklist items completed.

---

## Scope

**In Scope:**
{{ scope.in_scope if scope else 'Not defined' }}

**Out of Scope:**
{{ scope.out_scope if scope else 'Not defined' }}

{% if scope_entries %}### Scope Entries
{% for e in scope_entries %}- [{{ e.entry_type }}] {{ e.value }}
{% endfor %}{% endif %}

---

## Findings

{% for f in findings %}### {{ f.severity }} — {{ f.title }}

**CVSS Score:** {{ f.cvss_score or 'N/A' }}
**Status:** {{ f.status }}
**Phase:** {{ f.phase or 'N/A' }}

#### Description
{{ f.description or 'No description provided.' }}

#### Impact
{{ f.impact or 'No impact statement provided.' }}

#### Remediation
{{ f.remediation or 'No remediation provided.' }}

---

{% endfor %}

## Rules of Engagement

{{ engagement.rules_of_engagement or 'Not specified.' }}
"""
