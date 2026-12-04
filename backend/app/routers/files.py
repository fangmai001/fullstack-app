import logging
import uuid
from datetime import UTC, datetime
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..models import File, User

log = logging.getLogger(__name__)
router = APIRouter(prefix="/files", tags=["files"])


class CreateFileIn(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(max_length=100)
    size: int = Field(gt=0)


def _file_out(f: File) -> dict:
    return {
        "id": str(f.id),
        "filename": f.filename,
        "content_type": f.content_type,
        "size": f.size,
        "status": f.status,
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


def _owned_file(file_id: uuid.UUID, user: User, db: Session) -> File:
    f = db.get(File, file_id)
    # 不是自己的檔案一律回 404，不透露是否存在
    if f is None or f.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "找不到檔案")
    return f


def _clean_filename(name: str) -> str:
    name = PurePosixPath(name.replace("\\", "/")).name.strip()
    name = "".join(ch for ch in name if ch.isprintable())
    return name[:255] or "untitled"


@router.get("/limits")
def limits(_: User = Depends(get_current_user)):
    return {"max_bytes": get_settings().upload_max_bytes, "allowed_types": sorted(storage.ALLOWED_TYPES)}


@router.get("")
def list_files(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    files = db.scalars(
        select(File)
        .where(File.owner_id == user.id, File.status == "complete")
        .order_by(File.created_at.desc())
    ).all()
    return [_file_out(f) for f in files]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_upload(body: CreateFileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    if body.content_type not in storage.ALLOWED_TYPES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "不支援的檔案類型")
    if body.size > settings.upload_max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"檔案超過 {settings.upload_max_mb} MB 上限")

    f = File(owner_id=user.id, filename=_clean_filename(body.filename),
             content_type=body.content_type, size=body.size)
    db.add(f)
    db.commit()

    return {
        "id": str(f.id),
        "upload_url": storage.presign_upload(str(f.id), f.content_type, f.size),
        "expires_in": storage.UPLOAD_URL_TTL,
        # 前端 PUT 時必須帶這些 header（已納入簽章）
        "headers": {"Content-Type": f.content_type},
    }


@router.post("/{file_id}/complete")
def complete_upload(file_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = _owned_file(file_id, user, db)
    if f.status == "complete":
        return _file_out(f)

    key = str(f.id)
    head = storage.head_object(key)
    if head is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "尚未上傳完成")

    ok = head.get("ContentLength") == f.size and storage.matches_type(f.content_type, storage.read_head(key))
    if not ok:
        log.warning("檔案驗證失敗，刪除：%s (%s)", key, f.content_type)
        storage.delete_object(key)
        db.delete(f)
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "檔案內容與類型不符")

    f.status = "complete"
    f.completed_at = datetime.now(UTC)
    db.commit()
    return _file_out(f)


@router.get("/{file_id}")
def download(file_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = _owned_file(file_id, user, db)
    if f.status != "complete":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "找不到檔案")
    return {
        **_file_out(f),
        "url": storage.presign_download(str(f.id), f.filename),
        "expires_in": storage.DOWNLOAD_URL_TTL,
    }


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(file_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f = _owned_file(file_id, user, db)
    storage.delete_object(str(f.id))
    db.delete(f)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
