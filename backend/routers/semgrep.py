"""Local Semgrep scans and imported results, scoped to engagements."""

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Literal
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Engagement, SemgrepResult, SemgrepScan
from backend import semgrep_runner as runner
from backend.routers.code_scanner import _scan_dir
from backend.semgrep_settings import ScanSettings
from backend import semgrep_profiles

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
    result = {column.name: (getattr(row, column.name).isoformat() if isinstance(getattr(row, column.name), datetime)
                          else getattr(row, column.name)) for column in row.__table__.columns}
    coverage = result.pop('coverage_json', '')
    data = json.loads(coverage) if coverage else {}
    result['has_diagnostics'] = bool(data.pop('diagnostics', None))
    result.update(data if coverage else {'skipped_reasons': {}, 'skipped_details': [], 'skipped_details_truncated': False})
    result['coverage_available'] = 'skipped_reasons' in data
    settings = result.pop('settings_json', '')
    result['settings'] = json.loads(settings) if settings else None
    return result


class StartScan(BaseModel):
    repository: str
    profile: Literal['default', 'auto', 'bundled'] = 'default'
    settings: ScanSettings = Field(default_factory=ScanSettings)


@router.get('/engagements/{engagement_id}/semgrep/scanner')
def scanner_info(engagement_id: int):
    profiles = semgrep_profiles.profiles_info()
    selected = next(item for item in profiles if item['id'] == 'default')
    return {'available': bool(runner.executable()), 'default_profile': 'default', 'profiles': profiles,
            **{key: selected.get(key) for key in ('rule_pack', 'rule_count', 'languages', 'source')},
            'default_settings': ScanSettings().model_dump(),
            'limitations': 'Semgrep CE scans locally. Rule profiles are downloaded once and cached; source and metrics are not sent. Configure scope and resource limits below. Results require review.'}


@router.post('/engagements/{engagement_id}/semgrep/rule-profiles/{profile}/refresh')
async def refresh_profile(engagement_id: int, profile: Literal['default', 'auto'], request: Request):
    if not request.state.is_admin:
        raise HTTPException(403, 'Administrator access required')
    try:
        result = await semgrep_profiles.resolve_profile(profile, refresh=True)
    except semgrep_profiles.ProfileError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {key: value for key, value in result.items() if key != 'configs'}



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
    row = SemgrepScan(engagement_id=engagement_id, repository=name, profile=body.profile, rule_pack=body.profile, settings_json=body.settings.model_dump_json())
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


FINISHED_STATUSES = ('completed', 'partial', 'failed', 'cancelled', 'interrupted')


@router.delete('/engagements/{engagement_id}/semgrep/scans/{scan_id}', status_code=204)
def delete_scan_history_entry(engagement_id: int, scan_id: int, request: Request, db: Session = Depends(get_db)):
    if not request.state.is_admin:
        raise HTTPException(403, 'Administrator access required')
    removed = db.query(SemgrepScan).filter_by(engagement_id=engagement_id, id=scan_id).filter(
        SemgrepScan.status.in_(FINISHED_STATUSES)
    ).delete(synchronize_session=False)
    if not removed:
        raise HTTPException(409, 'Only finished history entries can be deleted. Refresh history and try again.')
    db.commit()


@router.delete('/engagements/{engagement_id}/semgrep/scans')
def clear_finished_history(engagement_id: int, request: Request, db: Session = Depends(get_db)):
    if not request.state.is_admin:
        raise HTTPException(403, 'Administrator access required')
    removed = db.query(SemgrepScan).filter_by(engagement_id=engagement_id).filter(
        SemgrepScan.status.in_(FINISHED_STATUSES)
    ).delete(synchronize_session=False)
    db.commit()
    return {'deleted': removed}


@router.get('/engagements/{engagement_id}/semgrep/scans/{scan_id}/diagnostics')
def scan_diagnostics(engagement_id: int, scan_id: int, db: Session = Depends(get_db)):
    row = db.query(SemgrepScan).filter_by(id=scan_id, engagement_id=engagement_id).first()
    if not row:
        raise HTTPException(404, 'History entry not found')
    return json.loads(row.coverage_json or '{}').get('diagnostics')
