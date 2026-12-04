"""每日清理：刪除超過 24 小時仍未完成的上傳，以及過期的 session。

執行：docker compose -f compose.yaml exec -T backend python -m app.cleanup
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from . import storage
from .db import SessionLocal
from .models import File, UserSession

log = logging.getLogger("cleanup")
PENDING_TTL = timedelta(hours=24)


def run() -> None:
    now = datetime.now(UTC)
    with SessionLocal() as db:
        stale = db.scalars(
            select(File).where(File.status == "pending", File.created_at < now - PENDING_TTL)
        ).all()
        removed = 0
        for f in stale:
            try:
                storage.delete_object(str(f.id))  # 物件不存在時 R2 也回成功
            except Exception:
                log.exception("刪除物件失敗，保留紀錄下次重試：%s", f.id)
                continue
            db.delete(f)
            removed += 1

        sessions = db.execute(delete(UserSession).where(UserSession.expires_at <= now)).rowcount
        db.commit()
    log.info("清理完成：未完成上傳 %d 筆、過期 session %d 筆", removed, sessions)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run()
