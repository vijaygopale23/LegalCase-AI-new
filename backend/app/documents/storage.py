import logging
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Document, FileDeletion
from ..models.connections import ConversationFile
from ..models.collaboration import Message

logger = logging.getLogger(__name__)
STORAGE_KEY = re.compile(r"[0-9a-f]{32}")


def storage_path(settings: Settings, key: str) -> Path:
    if not STORAGE_KEY.fullmatch(key):
        raise ValueError("Invalid private storage key.")
    root = settings.private_storage_path
    candidate = root / key
    if candidate.is_symlink() or candidate.resolve().parent != root:
        raise ValueError("The file is outside private storage.")
    return candidate


def queue_case_files(db: Session, case_id: str) -> None:
    db.execute(
        insert(FileDeletion).from_select(
            ["storage_key"],
            select(Document.storage_key).where(Document.case_id == case_id),
        ).on_conflict_do_nothing()
    )
    db.execute(insert(FileDeletion).from_select(["storage_key"], select(ConversationFile.storage_key).join(
        Message, Message.id == ConversationFile.message_id).where(Message.case_id == case_id)).on_conflict_do_nothing())


def queue_file(db: Session, key: str) -> None:
    db.execute(insert(FileDeletion).values(storage_key=key).on_conflict_do_nothing())


def drain_deletions(db: Session, settings: Settings) -> None:
    for item in db.scalars(select(FileDeletion)).all():
        try:
            storage_path(settings, item.storage_key).unlink(missing_ok=True)
        except (OSError, ValueError):
            logger.warning("Private file cleanup is pending.")
        else:
            db.delete(item)
    db.commit()
