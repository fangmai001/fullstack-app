import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import Note, User

router = APIRouter(prefix="/notes", tags=["notes"])

MAX_CONTENT = 100_000  # 字元
PREVIEW_LEN = 100


class NoteIn(BaseModel):
    title: str = Field(default="", max_length=200)
    content: str = Field(default="", max_length=MAX_CONTENT)


class NoteUpdate(NoteIn):
    # 前端上次拿到的 updated_at；和資料庫不同代表別處改過，回 409 避免覆蓋
    updated_at: datetime


def _note_out(n: Note) -> dict:
    return {
        "id": str(n.id),
        "title": n.title,
        "content": n.content,
        "created_at": n.created_at.isoformat(),
        "updated_at": n.updated_at.isoformat(),
    }


def _owned_note(note_id: uuid.UUID, user: User, db: Session, lock: bool = False) -> Note:
    n = db.get(Note, note_id, with_for_update=lock)
    # 不是自己的筆記一律回 404，不透露是否存在
    if n is None or n.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "找不到筆記")
    return n


@router.get("")
def list_notes(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Note.id, Note.title, func.substr(Note.content, 1, PREVIEW_LEN), Note.updated_at)
        .where(Note.owner_id == user.id)
        .order_by(Note.updated_at.desc())
    ).all()
    return [
        {"id": str(id_), "title": title, "preview": preview, "updated_at": updated_at.isoformat()}
        for id_, title, preview, updated_at in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_note(body: NoteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.now(UTC)
    n = Note(owner_id=user.id, title=body.title.strip(), content=body.content, created_at=now, updated_at=now)
    db.add(n)
    db.commit()
    return _note_out(n)


@router.get("/{note_id}")
def get_note(note_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _note_out(_owned_note(note_id, user, db))


@router.put("/{note_id}")
def update_note(
    note_id: uuid.UUID, body: NoteUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    n = _owned_note(note_id, user, db, lock=True)  # 鎖住這列，避免兩個請求同時通過版本檢查
    if n.updated_at != body.updated_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "筆記已在別處被修改，請重新整理頁面")
    n.title = body.title.strip()
    n.content = body.content
    n.updated_at = datetime.now(UTC)
    db.commit()
    return _note_out(n)


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_owned_note(note_id, user, db))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
