"""Key-value settings endpoints."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException

from ..core.db import get_connection
from ..schemas import SettingRead, SettingUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=list[SettingRead])
def list_settings() -> list[SettingRead]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM settings").fetchall()
    return [SettingRead(key=row["key"], value=row["value"], updated_at=row["updated_at"]) for row in rows]


@router.patch("/{key}", response_model=SettingRead)
def update_setting(key: str, payload: SettingUpdate) -> SettingRead:
    if key != payload.key:
        raise HTTPException(status_code=400, detail="Key mismatch")
    now = datetime.utcnow().isoformat()
    with get_connection() as conn:
        conn.execute(
            "REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
            (key, payload.value, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM settings WHERE key=?", (key,)).fetchone()
    return SettingRead(key=row["key"], value=row["value"], updated_at=row["updated_at"])
