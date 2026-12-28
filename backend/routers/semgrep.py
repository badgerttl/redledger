"""Local Semgrep scans and imported results, scoped to engagements."""

from datetime import datetime, timezone
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Engagement, SemgrepResult, SemgrepScan
from backend import semgrep_runner as runner
from backend.routers.code_scanner import _scan_dir

router = APIRouter(tags=["semgrep"])


def _serialize(r: SemgrepResult) -> dict:
    return {
        "id": r.id,
        "engagement_id": r.engagement_id,
        "check_id": r.check_id,
        "path": r.path,
        "line": r.line,
        "col": r.col,
        "message": r.message,
        "severity": r.severity,
        "lines": r.lines,
        "technology": r.technology or "",
        "vulnerability_class": r.vulnerability_class or "",
        "likelihood": r.likelihood or "",
        "impact": r.impact or "",
        "confidence": r.confidence or "",
        "cwe": r.cwe or "",
        "owasp": r.owasp or "",
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


class SemgrepFinding(BaseModel):
    check_id: str = ""
    path: str = ""
    line: int = 0
    col: int = 0
    message: str = ""
    severity: str = ""
    lines: str = ""
    technology: str = ""
    vulnerability_class: str = ""
    likelihood: str = ""
    impact: str = ""
    confidence: str = ""
    cwe: str = ""
    owasp: str = ""


@router.get("/engagements/{engagement_id}/semgrep")
def list_semgrep(engagement_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(SemgrepResult)
        .filter(SemgrepResult.engagement_id == engagement_id)
        .order_by(SemgrepResult.path, SemgrepResult.line)
        .all()
    )
    return [_serialize(r) for r in rows]


@router.post("/engagements/{engagement_id}/semgrep/bulk", status_code=201)
def bulk_create_semgrep(engagement_id: int, body: List[SemgrepFinding], db: Session = Depends(get_db)):
    if not db.query(Engagement).filter(Engagement.id == engagement_id).first():
        raise HTTPException(404, "Engagement not found")
    created = []
    for f in body:
        row = SemgrepResult(engagement_id=engagement_id, **f.model_dump())
        db.add(row)
        created.append(row)
    db.commit()
    for r in created:
        db.refresh(r)
    return [_serialize(r) for r in created]


@router.delete("/semgrep/{result_id}", status_code=204)
def delete_semgrep(result_id: int, db: Session = Depends(get_db)):
    row = db.query(SemgrepResult).filter(SemgrepResult.id == result_id).first()
    if not row:
        raise HTTPException(404, "Not found")
    db.delete(row)
    db.commit()


@router.delete("/engagements/{engagement_id}/semgrep", status_code=204)
def clear_semgrep(engagement_id: int, db: Session = Depends(get_db)):
    db.query(SemgrepResult).filter(SemgrepResult.engagement_id == engagement_id).delete()
    db.commit()


# Uploaded repositories are a shared administrator-only library, like AI review.
def _scan_dict(row):
    return {column.name: (getattr(row, column.name).isoformat() if isinstance(getattr(row, column.name), datetime)
                          else getattr(row, column.name)) for column in row.__table__.columns}


class StartScan(BaseModel):
    repository: str


@router.get('/engagements/{engagement_id}/semgrep/scanner')
def scanner_info(engagement_id: int):
    return {'available': bool(runner.executable()), 'rule_pack': runner.RULE_PACK,
            'limitations': 'Local baseline checks for Python, JavaScript/TypeScript, Java and PHP. Not a comprehensive security audit. Maximum 10,000 file/directory entries, 100 MB source, 1 MB per file and five minutes. Dependencies/build directories are excluded.'}


@router.get('/engagements/{engagement_id}/semgrep/scans')
def list_scans(engagement_id: int, db: Session = Depends(get_db)):
    return [_scan_dict(row) for row in db.query(SemgrepScan).filter_by(engagement_id=engagement_id).order_by(SemgrepScan.id.desc()).limit(100)]


@router.post('/engagements/{engagement_id}/semgrep/scans', status_code=202)
async def start_scan(engagement_id: int, body: StartScan, request: Request, db: Session = Depends(get_db)):
    if not request.state.is_admin:
        raise HTTPException(403, 'Administrator access required for the shared source library')
    binary = runner.executable()
    if not binary:
        raise HTTPException(503, 'Semgrep is not installed. Install the pinned runtime or use the RedLedger container image.')
    name = body.repository
    if not name or name in {'.', '..'} or '/' in name or '\\' in name or '\0' in name or len(name) > 255:
        raise HTTPException(422, 'Select an uploaded repository folder')
    source = Path(_scan_dir()).resolve() / name
    if source.is_symlink() or not source.is_dir():
        raise HTTPException(422, 'Uploaded repository is missing or is a symbolic link')
    if runner._tasks:
        raise HTTPException(409, 'A Semgrep scan is already running. Wait for it to finish or cancel it.')
    row = SemgrepScan(engagement_id=engagement_id, repository=name, rule_pack=runner.RULE_PACK)
    db.add(row); db.commit(); db.refresh(row)
    runner.launch(row.id, source, binary)
    return _scan_dict(row)


@router.post('/engagements/{engagement_id}/semgrep/scans/{scan_id}/cancel')
async def cancel_scan(engagement_id: int, scan_id: int, request: Request, db: Session = Depends(get_db)):
    if not request.state.is_admin:
        raise HTTPException(403, 'Administrator access required')
    row = db.get(SemgrepScan, scan_id)
    if not row or row.engagement_id != engagement_id:
        raise HTTPException(404, 'Scan not found')
    if row.status in {'queued', 'running'}:
        row.status = 'cancelled'
        row.finished_at = datetime.now(timezone.utc)
        row.error_message = 'Scan cancelled; existing results were retained.'
        db.commit()
        task = runner._tasks.get(scan_id)
        if task:
            task.cancel()
    return _scan_dict(row)
