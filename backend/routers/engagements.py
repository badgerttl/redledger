from pathlib import Path
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.data_paths import REPORT_DIR, UPLOAD_DIR
from backend.models import Engagement, Scope, Asset, Finding, Screenshot, EngagementMember, ReportRevision, ChatMessage, ChatThread, ChatRun, ChatThreadRead, ReportReview, evidence_finding
from backend.utils import seed_checklists

router = APIRouter(tags=["engagements"])


class EngagementCreate(BaseModel):
    name: str
    description: str = ""
    client_name: str = ""
    client_contact: str = ""
    start_date: str = ""
    end_date: str = ""
    rules_of_engagement: str = ""
    in_scope: str = ""
    out_scope: str = ""


class EngagementUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    client_name: Optional[str] = None
    client_contact: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    rules_of_engagement: Optional[str] = None


def _serialize(e: Engagement) -> dict:
    return {
        "id": e.id,
        "name": e.name,
        "description": e.description,
        "status": e.status,
        "client_name": e.client_name,
        "client_contact": e.client_contact,
        "start_date": e.start_date,
        "end_date": e.end_date,
        "rules_of_engagement": e.rules_of_engagement,
        "authorization_doc": e.authorization_doc,
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "updated_at": e.updated_at.isoformat() if e.updated_at else None,
    }


@router.get("/engagements")
def list_engagements(db: Session = Depends(get_db)):
    query = db.query(Engagement)
    if not db.info.get("is_admin"):
        query = query.join(EngagementMember).filter(EngagementMember.user_id == db.info.get("user_id"))
    return [_serialize(e) for e in query.order_by(Engagement.updated_at.desc()).all()]


@router.post("/engagements", status_code=201)
def create_engagement(body: EngagementCreate, db: Session = Depends(get_db)):
    payload = body.model_dump()
    in_scope = payload.pop("in_scope", "") or ""
    out_scope = payload.pop("out_scope", "") or ""
    eng = Engagement(**payload)
    db.add(eng)
    db.flush()
    db.add(Scope(engagement_id=eng.id, in_scope=in_scope, out_scope=out_scope))
    if db.info.get("user_id"):
        db.add(EngagementMember(engagement_id=eng.id, user_id=db.info["user_id"], role="editor"))
    db.commit()
    db.refresh(eng)
    seed_checklists(db, eng.id)
    return _serialize(eng)


@router.get("/engagements/{engagement_id}")
def get_engagement(engagement_id: int, db: Session = Depends(get_db)):
    eng = db.query(Engagement).filter(Engagement.id == engagement_id).first()
    if not eng:
        raise HTTPException(404, "Engagement not found")
    return _serialize(eng)


@router.patch("/engagements/{engagement_id}")
def update_engagement(engagement_id: int, body: EngagementUpdate, db: Session = Depends(get_db)):
    eng = db.query(Engagement).filter(Engagement.id == engagement_id).first()
    if not eng:
        raise HTTPException(404, "Engagement not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(eng, k, v)
    db.commit()
    db.refresh(eng)
    return _serialize(eng)


def _engagement_disk_files(engagement_id: int, db: Session) -> list[Path]:
    """Collect managed files; callers must commit the deletion before unlinking."""
    paths = []
    upload_root = UPLOAD_DIR.resolve()
    screenshots = (
        db.query(Screenshot)
        .outerjoin(Asset, Screenshot.asset_id == Asset.id)
        .outerjoin(Finding, Screenshot.finding_id == Finding.id)
        .filter(or_(Screenshot.engagement_id == engagement_id, Asset.engagement_id == engagement_id, Finding.engagement_id == engagement_id))
        .all()
    )
    for sc in screenshots:
        try:
            p = Path(sc.file_path).resolve()
            p.relative_to(upload_root)
        except (ValueError, OSError):
            continue
        paths.append(p)

    if REPORT_DIR.exists():
        for p in REPORT_DIR.glob(f"engagement_{engagement_id}_report*"):
            if not p.is_symlink():
                paths.append(p)
    return paths


def _purge_committed_files(paths):
    failures = 0
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            failures += 1
    if failures:
        logging.getLogger(__name__).warning("Deletion committed; %d managed files remain for private storage cleanup", failures)


@router.delete("/engagements/{engagement_id}", status_code=204)
def delete_engagement(engagement_id: int, db: Session = Depends(get_db)):
    eng = db.query(Engagement).filter(Engagement.id == engagement_id).first()
    if not eng:
        raise HTTPException(404, "Engagement not found")
    from backend.chat_runs import ensure_no_active
    ensure_no_active(db, engagement_id=engagement_id)
    db.query(ChatRun).filter_by(engagement_id=engagement_id).delete(synchronize_session=False)
    disk_files = _engagement_disk_files(engagement_id, db)
    asset_ids = [asset.id for asset in eng.assets]
    thread_ids = db.query(ChatThread.id).filter(or_(
        (ChatThread.context_type == "engagement") & (ChatThread.context_id == engagement_id),
        (ChatThread.context_type == "asset") & ChatThread.context_id.in_(asset_ids),
    ))
    db.query(ChatThreadRead).filter(ChatThreadRead.thread_id.in_(thread_ids)).delete(synchronize_session=False)
    db.query(ChatMessage).filter(or_(
        (ChatMessage.context_type == "engagement") & (ChatMessage.context_id == engagement_id),
        (ChatMessage.context_type == "asset") & ChatMessage.context_id.in_(asset_ids),
    )).delete(synchronize_session=False)
    db.query(ChatThread).filter(or_(
        (ChatThread.context_type == "engagement") & (ChatThread.context_id == engagement_id),
        (ChatThread.context_type == "asset") & ChatThread.context_id.in_(asset_ids),
    )).delete(synchronize_session=False)
    revision_ids = db.query(ReportRevision.id).filter_by(engagement_id=engagement_id)
    db.query(ReportReview).filter(ReportReview.revision_id.in_(revision_ids)).delete(synchronize_session=False)
    evidence_ids = [row.id for row in db.query(Screenshot)
                    .outerjoin(Asset, Screenshot.asset_id == Asset.id)
                    .outerjoin(Finding, Screenshot.finding_id == Finding.id)
                    .filter(or_(Screenshot.engagement_id == engagement_id,
                                Asset.engagement_id == engagement_id, Finding.engagement_id == engagement_id))]
    db.execute(evidence_finding.delete().where(evidence_finding.c.screenshot_id.in_(evidence_ids)))
    # Clear derivative references before deleting originals (SQLite foreign keys may be enabled).
    db.query(Screenshot).filter(Screenshot.id.in_(evidence_ids)).update({"original_id": None}, synchronize_session=False)
    db.query(Screenshot).filter(Screenshot.id.in_(evidence_ids)).delete(synchronize_session=False)
    db.query(ReportRevision).filter_by(engagement_id=engagement_id).delete()
    db.query(EngagementMember).filter_by(engagement_id=engagement_id).delete()
    db.delete(eng)
    db.commit()
    _purge_committed_files(disk_files)
