import time
from pathlib import Path

import aiosqlite

DB_PATH = Path(__file__).resolve().parent / "funnel_state.sqlite"


SCHEMA = """
CREATE TABLE IF NOT EXISTS funnel_user (
    user_id INTEGER PRIMARY KEY,
    track TEXT NOT NULL DEFAULT 'default',
    step_index INTEGER NOT NULL DEFAULT 0,
    next_send_at REAL NOT NULL,
    started_at REAL NOT NULL,
    paused INTEGER NOT NULL DEFAULT 0,
    completed INTEGER NOT NULL DEFAULT 0,
    lead_magnet_clicked INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS funnel_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    event TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_funnel_next ON funnel_user (next_send_at, paused, completed);
"""


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()


async def log_event(user_id: int, event: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO funnel_events (user_id, event, created_at) VALUES (?, ?, ?)",
            (user_id, event, time.time()),
        )
        await db.commit()


async def get_user(user_id: int) -> aiosqlite.Row | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM funnel_user WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
            return row


async def ensure_funnel_row(user_id: int, first_delay_sec: float) -> bool:
    """Первая активация воронки, если строки ещё нет. True — только что создана запись."""
    row = await get_user(user_id)
    if row is not None:
        return False
    now = time.time()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO funnel_user (user_id, track, step_index, next_send_at, started_at, paused, completed, lead_magnet_clicked)
            VALUES (?, 'default', 0, ?, ?, 0, 0, 0)
            """,
            (user_id, now + first_delay_sec, now),
        )
        await db.commit()
    await log_event(user_id, "funnel_started")
    return True


async def set_paused(user_id: int, paused: bool) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE funnel_user SET paused = ? WHERE user_id = ?",
            (1 if paused else 0, user_id),
        )
        await db.commit()


async def set_track_roadmap(user_id: int, step_index: int) -> int:
    """Выставить ветку roadmap и скорректировать индекс. Возвращает новый step_index."""
    new_idx = step_index
    if step_index >= 3:
        new_idx = step_index - 1
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE funnel_user SET track = 'roadmap', step_index = ? WHERE user_id = ?",
            (new_idx, user_id),
        )
        await db.commit()
    return new_idx


async def set_lead_magnet_clicked(user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE funnel_user SET lead_magnet_clicked = 1 WHERE user_id = ?",
            (user_id,),
        )
        await db.commit()


async def advance_user(user_id: int, next_send_at: float, next_index: int, completed: bool) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE funnel_user
            SET step_index = ?, next_send_at = ?, completed = ?
            WHERE user_id = ?
            """,
            (next_index, next_send_at, 1 if completed else 0, user_id),
        )
        await db.commit()


async def fetch_due_users(now: float, only_user_id: int | None = None) -> list[aiosqlite.Row]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if only_user_id is not None:
            sql = """
            SELECT * FROM funnel_user
            WHERE paused = 0 AND completed = 0 AND next_send_at <= ? AND user_id = ?
            """
            params = (now, only_user_id)
        else:
            sql = """
            SELECT * FROM funnel_user
            WHERE paused = 0 AND completed = 0 AND next_send_at <= ?
            """
            params = (now,)
        async with db.execute(sql, params) as cur:
            rows = await cur.fetchall()
            return list(rows)
