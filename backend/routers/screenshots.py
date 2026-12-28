"""Engagement evidence library; legacy screenshot routes remain compatible."""
import hashlib
import io
import os
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, text
from sqlalchemy.orm import Session
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from backend.database import get_db
from backend.models import Screenshot, Asset, Finding

router = APIRouter(tags=["screenshots"])
DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parent.parent.parent / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
ALLOWED_MIME_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf"}


def migrate_evidence(engine):
    """Populate ownership/provenance without changing originals or trusting unsafe paths.

    Missing legacy files retain an empty hash and are explicitly shown as missing.
    A known hash is never replaced, so later tampering remains detectable.
    """
    with engine.begin() as conn:
        conn.execute(text("""UPDATE screenshots SET engagement_id = COALESCE(
            (SELECT engagement_id FROM findings WHERE id = screenshots.finding_id),
            (SELECT engagement_id FROM assets WHERE id = screenshots.asset_id))
            WHERE engagement_id IS NULL"""))
        conn.execute(text("UPDATE screenshots SET captured_at = COALESCE(created_at, '') WHERE captured_at = ''"))
        for row in conn.execute(text("SELECT id, file_path FROM screenshots WHERE sha256 = ''")).mappings():
            try:
                path = _safe_path(row['file_path'])
                content = path.read_bytes()
            except (OSError, HTTPException):
                continue  # The library exposes missing/unsafe integrity status; no invented hash.
            conn.execute(text("UPDATE screenshots SET sha256 = :sha WHERE id = :id"),
                         {'sha': hashlib.sha256(content).hexdigest(), 'id': row['id']})


def _safe_path(raw):
    path = Path(raw)
    try:
        resolved = path.resolve()
        resolved.relative_to(UPLOAD_DIR.resolve())
        if path.is_symlink():
            raise ValueError()
    except (ValueError, OSError):
        raise HTTPException(409, "Evidence path is outside the managed library")
    return resolved


def verified_bytes(sc):
    try:
        content = _safe_path(sc.file_path).read_bytes()
    except OSError:
        raise HTTPException(409, "Evidence file is missing or unreadable")
    if sc.sha256 and hashlib.sha256(content).hexdigest() != sc.sha256:
        raise HTTPException(409, "Evidence integrity check failed")
    return content


def _integrity(sc):
    try:
        verified_bytes(sc)
        return 'verified' if sc.sha256 else 'unverified'
    except HTTPException as error:
        return error.detail


def _serialize(s: Screenshot) -> dict:
    return {
        "id": s.id, "engagement_id": s.engagement_id,
        "asset_id": s.asset_id, "finding_id": s.finding_id,
        "finding_ids": sorted({f.id for f in s.linked_findings} | ({s.finding_id} if s.finding_id else set())),
        "filename": s.filename, "caption": s.caption,
        "captured_at": s.captured_at, "sha256": s.sha256,
        "original_id": s.original_id, "is_redacted": s.original_id is not None,
        "redaction_note": s.redaction_note, "archived": s.archived,
        "integrity": _integrity(s),
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


def finding_evidence(db, finding_id):
    return db.query(Screenshot).filter(Screenshot.archived.is_(False), or_(
        Screenshot.finding_id == finding_id,
        Screenshot.linked_findings.any(Finding.id == finding_id),
    )).order_by(Screenshot.created_at, Screenshot.id).all()


def _get(db, screenshot_id):
    sc = db.get(Screenshot, screenshot_id)
    if not sc:
        raise HTTPException(404, "Evidence not found")
    return sc


def _validate_content(content, mime):
    if mime == 'application/pdf':
        if not content.startswith(b'%PDF-'):
            raise HTTPException(415, "Invalid PDF file")
        return '.pdf'
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > 40_000_000:
                raise HTTPException(413, "Image exceeds 40 million pixels")
            ext = {'PNG': '.png', 'JPEG': '.jpg', 'GIF': '.gif', 'WEBP': '.webp'}.get(image.format)
            image.verify()
            if not ext:
                raise HTTPException(415, "Unsupported image format")
            return ext
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(415, "Invalid image file")


def _persist(content, extension, filename, caption, db, **fields):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / f"{uuid.uuid4().hex}{extension}"
    try:
        with dest.open('xb') as output:
            os.chmod(dest, 0o600)
            output.write(content)
        sc = Screenshot(file_path=str(dest), filename=Path(filename).name,
                        caption=caption, sha256=hashlib.sha256(content).hexdigest(), **fields)
        db.add(sc)
        db.commit()
        db.refresh(sc)
        return sc
    except Exception:
        db.rollback()
        dest.unlink(missing_ok=True)
        raise


async def _save_screenshot(file, caption, db, asset_id=None, finding_id=None, engagement_id=None, captured_at=''):
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(415, "Allowed evidence: PNG, JPEG, GIF, WebP or PDF")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File exceeds 50 MB limit")
    ext = _validate_content(content, file.content_type)
    if asset_id:
        engagement_id = db.get(Asset, asset_id).engagement_id
    if finding_id:
        engagement_id = db.get(Finding, finding_id).engagement_id
    return _persist(content, ext, file.filename or ('evidence' + ext), caption, db,
                    asset_id=asset_id, finding_id=finding_id, engagement_id=engagement_id,
                    captured_at=captured_at or datetime.utcnow().isoformat())


@router.post("/assets/{asset_id}/screenshots", status_code=201)
async def upload_asset_screenshot(asset_id: int, file: UploadFile = File(...), caption: str = Form(""), db: Session = Depends(get_db)):
    if not db.get(Asset, asset_id):
        raise HTTPException(404, "Asset not found")
    return _serialize(await _save_screenshot(file, caption, db, asset_id=asset_id))


@router.post("/findings/{finding_id}/screenshots", status_code=201)
async def upload_finding_screenshot(finding_id: int, file: UploadFile = File(...), caption: str = Form(""), db: Session = Depends(get_db)):
    if not db.get(Finding, finding_id):
        raise HTTPException(404, "Finding not found")
    return _serialize(await _save_screenshot(file, caption, db, finding_id=finding_id))


@router.get("/engagements/{engagement_id}/evidence")
def list_evidence(engagement_id: int, include_archived: bool = False, db: Session = Depends(get_db)):
    query = db.query(Screenshot).filter(Screenshot.engagement_id == engagement_id)
    if not include_archived:
        query = query.filter(Screenshot.archived.is_(False))
    return [_serialize(s) for s in query.order_by(Screenshot.created_at.desc()).all()]


@router.post("/engagements/{engagement_id}/evidence", status_code=201)
async def upload_evidence(engagement_id: int, file: UploadFile = File(...), caption: str = Form(""), captured_at: str = Form(""), db: Session = Depends(get_db)):
    if captured_at:
        _capture_date(captured_at)
    return _serialize(await _save_screenshot(file, caption, db, engagement_id=engagement_id, captured_at=captured_at))


def _capture_date(value):
    try:
        datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise HTTPException(422, "Capture date must be ISO 8601")
    return value


class EvidenceUpdate(BaseModel):
    caption: str | None = Field(default=None, max_length=10000)
    captured_at: str | None = None
    finding_ids: list[int] | None = None
    archived: bool | None = None

    @field_validator('captured_at')
    @classmethod
    def valid_date(cls, value):
        return _capture_date(value) if value else value


@router.patch("/screenshots/{screenshot_id}")
def update_evidence(screenshot_id: int, body: EvidenceUpdate, db: Session = Depends(get_db)):
    sc = _get(db, screenshot_id)
    values = body.model_dump(exclude_unset=True)
    ids = values.pop('finding_ids', None)
    for key, value in values.items():
        if value is None:
            raise HTTPException(422, "Evidence metadata cannot be null")
        setattr(sc, key, value)
    if ids is not None:
        findings = db.query(Finding).filter(Finding.id.in_(set(ids)), Finding.engagement_id == sc.engagement_id).all()
        if len(findings) != len(set(ids)):
            raise HTTPException(422, "Evidence links must belong to this engagement")
        sc.finding_id = None
        sc.linked_findings = findings
    db.commit()
    db.refresh(sc)
    return _serialize(sc)


class Redaction(BaseModel):
    rectangles: list[tuple[int, int, int, int]] = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=10000)


@router.post("/screenshots/{screenshot_id}/redactions", status_code=201)
def redact_evidence(screenshot_id: int, body: Redaction, db: Session = Depends(get_db)):
    original = _get(db, screenshot_id)
    content = verified_bytes(original)
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.width * image.height > 40_000_000:
                raise HTTPException(413, "Image exceeds 40 million pixels")
            if getattr(image, 'n_frames', 1) > 1:
                raise HTTPException(422, "Animated evidence must be converted to a reviewed static image before redaction")
            # Match browser display coordinates for EXIF-rotated photographs.
            oriented = ImageOps.exif_transpose(image)
            pixels = Image.new('RGB', oriented.size)
            pixels.paste(oriented.convert('RGB'))
            drawing = ImageDraw.Draw(pixels)
            for x, y, width, height in body.rectangles:
                if min(x, y) < 0 or min(width, height) < 1 or x + width > pixels.width or y + height > pixels.height:
                    raise HTTPException(422, "Redaction rectangle is outside the image")
                drawing.rectangle((x, y, x + width - 1, y + height - 1), fill='black')
            # New pixel-only PNG: no original metadata or concealed image layers.
            result = io.BytesIO()
            pixels.save(result, format='PNG')
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(415, "Rectangle redaction supports static images; PDF requires a separately reviewed redacted copy")
    sc = _persist(result.getvalue(), '.png', Path(original.filename).stem + '-redacted.png', original.caption, db,
                  engagement_id=original.engagement_id, asset_id=original.asset_id, finding_id=original.finding_id,
                  captured_at=original.captured_at, original_id=original.original_id or original.id, redaction_note=body.note,
                  linked_findings=list(original.linked_findings))
    return _serialize(sc)


@router.get("/screenshots/{screenshot_id}")
def get_screenshot_meta(screenshot_id: int, db: Session = Depends(get_db)):
    return _serialize(_get(db, screenshot_id))


@router.get("/screenshots/{screenshot_id}/file")
def get_screenshot_file(screenshot_id: int, db: Session = Depends(get_db)):
    sc = _get(db, screenshot_id)
    content = verified_bytes(sc)
    # Download only; browsers must not interpret uploaded active documents as app content.
    from urllib.parse import quote
    return Response(content, media_type='application/octet-stream', headers={
        'Content-Disposition': "attachment; filename*=UTF-8''" + quote(sc.filename, safe=''),
        'Content-Security-Policy': "default-src 'none'; sandbox",
        'X-Content-Type-Options': 'nosniff',
    })


@router.get("/assets/{asset_id}/screenshots")
def list_asset_screenshots(asset_id: int, db: Session = Depends(get_db)):
    return [_serialize(s) for s in db.query(Screenshot).filter(Screenshot.asset_id == asset_id, Screenshot.archived.is_(False)).order_by(Screenshot.created_at.desc()).all()]


@router.get("/findings/{finding_id}/screenshots")
def list_finding_screenshots(finding_id: int, db: Session = Depends(get_db)):
    return [_serialize(s) for s in finding_evidence(db, finding_id)]


@router.delete("/screenshots/{screenshot_id}", status_code=204)
def delete_screenshot(screenshot_id: int, db: Session = Depends(get_db)):
    # Legacy Remove hides evidence, preserving the original for recovery and history.
    sc = _get(db, screenshot_id)
    sc.archived = True
    db.commit()
