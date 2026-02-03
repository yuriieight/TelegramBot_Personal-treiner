import aiosqlite
from typing import Optional, List, Any
from contextlib import asynccontextmanager

from app.config import settings
from app.utils import now_iso
from app.seed import SEED_EXERCISES, SEED_WORKOUTS

SCHEMA_SQL = '''
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  user_id INTEGER PRIMARY KEY,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exercises (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER, -- null => global template
  name TEXT NOT NULL,
  muscle TEXT NOT NULL,
  equipment TEXT NOT NULL,
  instructions TEXT,
  created_at TEXT NOT NULL,
  UNIQUE(user_id, name)
);

CREATE TABLE IF NOT EXISTS workouts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER, -- null => global template
  name TEXT NOT NULL,
  focus TEXT NOT NULL,
  day_of_week INTEGER,
  created_at TEXT NOT NULL,
  UNIQUE(user_id, name)
);

CREATE TABLE IF NOT EXISTS workout_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  workout_id INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
  exercise_id INTEGER NOT NULL REFERENCES exercises(id),
  ord INTEGER NOT NULL,
  sets INTEGER NOT NULL,
  reps INTEGER NOT NULL,
  rest_sec INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  workout_id INTEGER REFERENCES workouts(id),
  started_at TEXT NOT NULL,
  finished_at TEXT
);

CREATE TABLE IF NOT EXISTS session_sets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  exercise_id INTEGER NOT NULL REFERENCES exercises(id),
  set_no INTEGER NOT NULL,
  weight REAL,
  reps INTEGER,
  rpe REAL
);

CREATE TABLE IF NOT EXISTS membership (
  user_id INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
  purchased_on TEXT NOT NULL,   -- YYYY-MM-DD
  valid_until TEXT NOT NULL,    -- YYYY-MM-DD
  total_sessions INTEGER NOT NULL,
  used_sessions INTEGER NOT NULL DEFAULT 0
);
'''


@asynccontextmanager
async def get_db():
    async with aiosqlite.connect(settings.DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys = ON")
        yield db


async def init_db() -> None:
    async with get_db() as db:
        await db.executescript(SCHEMA_SQL)
        await db.commit()


async def exec(sql: str, params: tuple = ()) -> None:
    async with get_db() as db:
        await db.execute(sql, params)
        await db.commit()


async def fetchone(sql: str, params: tuple = ()):
    async with get_db() as db:
        async with db.execute(sql, params) as cur:
            return await cur.fetchone()


async def fetchall(sql: str, params: tuple = ()):
    async with get_db() as db:
        async with db.execute(sql, params) as cur:
            return await cur.fetchall()


async def ensure_user(user_id: int) -> None:
    row = await fetchone("SELECT user_id FROM users WHERE user_id=?", (user_id,))
    if not row:
        await exec("INSERT INTO users(user_id, created_at) VALUES (?,?)", (user_id, now_iso()))


async def create_exercise(user_id: Optional[int], name: str, muscle: str, equipment: str, instructions: str) -> int:
    await exec(
        "INSERT INTO exercises(user_id, name, muscle, equipment, instructions, created_at) VALUES (?,?,?,?,?,?)",
        (user_id, name, muscle, equipment, instructions, now_iso())
    )
    row = await fetchone("SELECT id FROM exercises WHERE user_id IS ? AND name=?", (user_id, name))
    return int(row["id"])


async def get_exercise(ex_id: int, user_id: int):
    return await fetchone("SELECT * FROM exercises WHERE id=? AND (user_id=? OR user_id IS NULL)", (ex_id, user_id))


async def find_exercises(user_id: int, muscle: Optional[str], query: Optional[str], page: int, page_size: int = 10):
    params: List[Any] = [user_id]
    where = "(user_id=? OR user_id IS NULL)"
    if muscle:
        where += " AND muscle=?"
        params.append(muscle)
    if query:
        where += " AND name LIKE ?"
        params.append(f"%{query}%")

    count_row = await fetchone(f"SELECT COUNT(*) AS c FROM exercises WHERE {where}", tuple(params))
    total = int(count_row["c"]) if count_row else 0
    offset = page * page_size
    rows = await fetchall(
        f"SELECT * FROM exercises WHERE {where} ORDER BY muscle, name LIMIT ? OFFSET ?",
        tuple(params + [page_size, offset])
    )
    return rows, total


async def update_exercise(ex_id: int, field: str, value) -> None:
    await exec(f"UPDATE exercises SET {field}=? WHERE id=?", (value, ex_id))


async def delete_exercise(ex_id: int) -> None:
    await exec("DELETE FROM exercises WHERE id=?", (ex_id,))


async def _unique_name_for_user(table: str, user_id: int, base_name: str) -> str:
    name = base_name
    n = 1
    while True:
        row = await fetchone(f"SELECT 1 FROM {table} WHERE user_id=? AND name=?", (user_id, name))
        if not row:
            return name
        n += 1
        name = f"{base_name} ({n})"


async def clone_exercise_to_user(ex_id: int, user_id: int) -> int:
    row = await get_exercise(ex_id, user_id)
    if not row:
        raise ValueError("exercise not found")
    if row["user_id"] == user_id:
        return int(row["id"])

    new_name = await _unique_name_for_user("exercises", user_id, row["name"])
    new_id = await create_exercise(
        user_id=user_id,
        name=new_name,
        muscle=row["muscle"],
        equipment=row["equipment"],
        instructions=row["instructions"] or ""
    )
    return new_id


async def create_workout(user_id: Optional[int], name: str, focus: str, day_of_week: Optional[int]) -> int:
    await exec(
        "INSERT INTO workouts(user_id, name, focus, day_of_week, created_at) VALUES (?,?,?,?,?)",
        (user_id, name, focus, day_of_week, now_iso())
    )
    row = await fetchone("SELECT id FROM workouts WHERE user_id IS ? AND name=?", (user_id, name))
    return int(row["id"])


async def get_workout(workout_id: int, user_id: int):
    return await fetchone("SELECT * FROM workouts WHERE id=? AND (user_id=? OR user_id IS NULL)", (workout_id, user_id))


async def list_workouts(user_id: int, day_of_week: Optional[int] = None, focus: Optional[str] = None,
                        only_mine: bool = False):
    params: List[Any] = [user_id]
    where = "(user_id=?)" if only_mine else "(user_id=? OR user_id IS NULL)"
    if day_of_week is not None:
        where += " AND (day_of_week IS NULL OR day_of_week=?)"
        params.append(day_of_week)
    if focus:
        where += " AND focus=?"
        params.append(focus)
    return await fetchall(
        f"SELECT * FROM workouts WHERE {where} ORDER BY (day_of_week IS NULL), day_of_week, name",
        tuple(params)
    )


async def get_workout_items(workout_id: int):
    return await fetchall('''
        SELECT wi.*, e.name AS ex_name, e.muscle AS ex_muscle, e.equipment AS ex_eq
        FROM workout_items wi
        JOIN exercises e ON e.id = wi.exercise_id
        WHERE wi.workout_id=?
        ORDER BY wi.ord ASC, wi.id ASC
    ''', (workout_id,))


async def add_workout_item(workout_id: int, exercise_id: int, sets: int, reps: int, rest_sec: int) -> None:
    row = await fetchone("SELECT COALESCE(MAX(ord),0) AS m FROM workout_items WHERE workout_id=?", (workout_id,))
    ordv = int(row["m"]) + 1
    await exec(
        "INSERT INTO workout_items(workout_id, exercise_id, ord, sets, reps, rest_sec) VALUES (?,?,?,?,?,?)",
        (workout_id, exercise_id, ordv, sets, reps, rest_sec)
    )


async def update_workout_item(item_id: int, sets: int, reps: int, rest_sec: int) -> None:
    await exec("UPDATE workout_items SET sets=?, reps=?, rest_sec=? WHERE id=?", (sets, reps, rest_sec, item_id))


async def delete_workout_item(item_id: int) -> None:
    await exec("DELETE FROM workout_items WHERE id=?", (item_id,))


async def update_workout(workout_id: int, field: str, value) -> None:
    await exec(f"UPDATE workouts SET {field}=? WHERE id=?", (value, workout_id))


async def delete_workout(workout_id: int) -> None:
    await exec("DELETE FROM workouts WHERE id=?", (workout_id,))


async def clone_workout_to_user(workout_id: int, user_id: int) -> int:
    w = await get_workout(workout_id, user_id)
    if not w:
        raise ValueError("workout not found")
    if w["user_id"] == user_id:
        return int(w["id"])

    base_name = w["name"]
    new_name = await _unique_name_for_user("workouts", user_id, base_name)
    new_id = await create_workout(user_id, new_name, w["focus"], w["day_of_week"])

    items = await get_workout_items(int(w["id"]))
    for it in items:
        await add_workout_item(
            workout_id=new_id,
            exercise_id=int(it["exercise_id"]),
            sets=int(it["sets"]),
            reps=int(it["reps"]),
            rest_sec=int(it["rest_sec"]),
        )
    return new_id


async def start_session(user_id: int, workout_id: int) -> int:
    await exec("INSERT INTO sessions(user_id, workout_id, started_at) VALUES (?,?,?)", (user_id, workout_id, now_iso()))
    row = await fetchone("SELECT id FROM sessions WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,))
    return int(row["id"])


async def finish_session(session_id: int) -> None:
    await exec("UPDATE sessions SET finished_at=? WHERE id=?", (now_iso(), session_id))


async def add_session_set(session_id: int, exercise_id: int, set_no: int, weight, reps) -> None:
    await exec(
        "INSERT INTO session_sets(session_id, exercise_id, set_no, weight, reps, rpe) VALUES (?,?,?,?,?,?)",
        (session_id, exercise_id, set_no, weight, reps, None)
    )


async def count_sessions(user_id: int, since_iso: Optional[str] = None) -> int:
    if since_iso:
        row = await fetchone(
            "SELECT COUNT(*) AS c FROM sessions WHERE user_id=? AND finished_at IS NOT NULL AND finished_at >= ?",
            (user_id, since_iso)
        )
    else:
        row = await fetchone(
            "SELECT COUNT(*) AS c FROM sessions WHERE user_id=? AND finished_at IS NOT NULL",
            (user_id,)
        )
    return int(row["c"]) if row else 0


async def top_prs(user_id: int, limit: int = 5):
    return await fetchall('''
        SELECT e.name AS ex_name, MAX(ss.weight) AS max_w
        FROM session_sets ss
        JOIN sessions s ON s.id = ss.session_id
        JOIN exercises e ON e.id = ss.exercise_id
        WHERE s.user_id=? AND s.finished_at IS NOT NULL AND ss.weight IS NOT NULL
        GROUP BY ss.exercise_id
        ORDER BY max_w DESC
        LIMIT ?
    ''', (user_id, limit))


async def month_workout_days(user_id: int, year: int, month: int):
    ym = f"{year:04d}-{month:02d}"
    rows = await fetchall('''
        SELECT finished_at FROM sessions
        WHERE user_id=? AND finished_at IS NOT NULL AND substr(finished_at,1,7)=?
    ''', (user_id, ym))
    days = set()
    for r in rows:
        try:
            days.add(int(str(r["finished_at"])[8:10]))
        except Exception:
            pass
    return days


async def exercise_last_sets(user_id: int, ex_id: int, limit: int = 15):
    return await fetchall('''
        SELECT s.finished_at, ss.weight, ss.reps, ss.set_no
        FROM session_sets ss
        JOIN sessions s ON s.id = ss.session_id
        WHERE s.user_id=? AND ss.exercise_id=? AND s.finished_at IS NOT NULL
          AND ss.weight IS NOT NULL AND ss.reps IS NOT NULL
        ORDER BY s.finished_at DESC
        LIMIT ?
    ''', (user_id, ex_id, limit))


async def exercise_pr(user_id: int, ex_id: int):
    row = await fetchone('''
        SELECT MAX(weight) AS mx
        FROM session_sets ss
        JOIN sessions s ON s.id = ss.session_id
        WHERE s.user_id=? AND ss.exercise_id=? AND s.finished_at IS NOT NULL
    ''', (user_id, ex_id))
    return row["mx"] if row else None


async def get_membership(user_id: int):
    return await fetchone("SELECT * FROM membership WHERE user_id=?", (user_id,))


async def upsert_membership(user_id: int, purchased_on: str, valid_until: str, total_sessions: int):
    row = await get_membership(user_id)
    if row:
        await exec('''
            UPDATE membership
            SET purchased_on=?, valid_until=?, total_sessions=?, used_sessions=0
            WHERE user_id=?
        ''', (purchased_on, valid_until, total_sessions, user_id))
    else:
        await exec('''
            INSERT INTO membership(user_id, purchased_on, valid_until, total_sessions, used_sessions)
            VALUES (?,?,?,?,0)
        ''', (user_id, purchased_on, valid_until, total_sessions))


async def delete_membership(user_id: int):
    await exec("DELETE FROM membership WHERE user_id=?", (user_id,))


async def increment_membership_if_active(user_id: int, today_iso: str):
    row = await get_membership(user_id)
    if not row:
        return
    if row["used_sessions"] >= row["total_sessions"]:
        return
    if today_iso > row["valid_until"]:
        return
    await exec("UPDATE membership SET used_sessions = used_sessions + 1 WHERE user_id=?", (user_id,))


async def seed_if_empty() -> None:
    row = await fetchone("SELECT COUNT(*) AS c FROM exercises", ())
    if row and int(row["c"]) == 0:
        for name, muscle, eq, ins in SEED_EXERCISES:
            await create_exercise(None, name, muscle, eq, ins or "")

    row2 = await fetchone("SELECT COUNT(*) AS c FROM workouts", ())
    if row2 and int(row2["c"]) == 0:
        ex_rows = await fetchall("SELECT id, name FROM exercises", ())
        ex_map = {r["name"]: int(r["id"]) for r in ex_rows}
        for w_name, focus, dow, items in SEED_WORKOUTS:
            wid = await create_workout(None, w_name, focus, dow)
            for ex_name, sets, reps, rest in items:
                ex_id = ex_map.get(ex_name)
                if ex_id:
                    await add_workout_item(wid, ex_id, int(sets), int(reps), int(rest))


# --- ФУНКЦІЇ СОРТУВАННЯ ---

async def normalize_workout_order(workout_id: int):
    """
    Перезаписує поле 'ord' числами 1, 2, 3...
    Це гарантує, що порядок буде цілісним.
    """
    async with get_db() as db:
        async with db.execute("SELECT id FROM workout_items WHERE workout_id=? ORDER BY ord ASC, id ASC",
                              (workout_id,)) as cursor:
            rows = await cursor.fetchall()

        for i, row in enumerate(rows, 1):
            await db.execute("UPDATE workout_items SET ord=? WHERE id=?", (i, row['id']))

        await db.commit()


async def swap_workout_items(item_id1: int, item_id2: int) -> bool:
    """
    Міняє місцями порядок двох вправ.
    """
    async with get_db() as db:
        async with db.execute("SELECT id, ord FROM workout_items WHERE id IN (?, ?)", (item_id1, item_id2)) as cursor:
            rows = await cursor.fetchall()

        if len(rows) != 2:
            return False

        row_map = {row['id']: row['ord'] for row in rows}
        ord1 = row_map[item_id1]
        ord2 = row_map[item_id2]

        await db.execute("UPDATE workout_items SET ord=? WHERE id=?", (ord2, item_id1))
        await db.execute("UPDATE workout_items SET ord=? WHERE id=?", (ord1, item_id2))

        await db.commit()
    return True


async def move_item_to_position(item_id: int, new_position: int) -> bool:
    """
    Переміщує вправу на конкретну позицію (1, 2, 3...), зсуваючи інші.
    """
    async with get_db() as db:
        # Отримуємо ID тренування для цього елемента
        async with db.execute("SELECT workout_id FROM workout_items WHERE id=?", (item_id,)) as cursor:
            row = await cursor.fetchone()
            if not row:
                return False
            wid = row['workout_id']

        # Отримуємо ВСІ елементи тренування в поточному порядку
        async with db.execute("SELECT id FROM workout_items WHERE workout_id=? ORDER BY ord ASC, id ASC",
                              (wid,)) as cursor:
            all_rows = await cursor.fetchall()

        # Створюємо список ID
        ids = [r['id'] for r in all_rows]

        if item_id not in ids:
            return False

        # Видаляємо зі старої позиції
        ids.remove(item_id)

        # Вставляємо на нову (коригуємо індекс, бо користувач вводить 1..N, а список 0..N-1)
        # Обмежуємо індекс, щоб не вийшов за межі
        target_idx = max(0, min(new_position - 1, len(ids)))
        ids.insert(target_idx, item_id)

        # Перезаписуємо ord для всіх
        for i, iid in enumerate(ids, 1):
            await db.execute("UPDATE workout_items SET ord=? WHERE id=?", (i, iid))

        await db.commit()
    return True