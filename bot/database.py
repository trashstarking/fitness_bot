import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from bot.config import DB_PATH


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                gender TEXT NOT NULL,
                weight REAL NOT NULL,
                height REAL NOT NULL,
                age INTEGER NOT NULL,
                activity INTEGER NOT NULL,
                goal TEXT NOT NULL,
                water_goal INTEGER NOT NULL,
                calorie_goal INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS daily_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                log_type TEXT NOT NULL, -- 'water' | 'food' | 'workout'
                item_name TEXT NOT NULL,
                amount REAL DEFAULT 0,
                calories REAL DEFAULT 0,
                protein REAL DEFAULT 0,
                fat REAL DEFAULT 0,
                carbs REAL DEFAULT 0,
                extra_water INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                event_name TEXT NOT NULL,
                properties TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_logs_user_date
                ON daily_logs (user_id, log_date);

            CREATE INDEX IF NOT EXISTS idx_events_user_name
                ON events (user_id, event_name);
            """
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def upsert_user(
    user_id: int,
    gender: str,
    weight: float,
    height: float,
    age: int,
    activity: int,
    goal: str,
    water_goal: int,
    calorie_goal: int,
) -> None:
    now = _now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (
                user_id, gender, weight, height, age, activity, goal,
                water_goal, calorie_goal, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                gender = excluded.gender,
                weight = excluded.weight,
                height = excluded.height,
                age = excluded.age,
                activity = excluded.activity,
                goal = excluded.goal,
                water_goal = excluded.water_goal,
                calorie_goal = excluded.calorie_goal,
                updated_at = excluded.updated_at
            """,
            (user_id, gender, weight, height, age, activity, goal, water_goal, calorie_goal, now, now),
        )


def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def add_log(
    user_id: int,
    log_type: str,
    item_name: str,
    amount: float = 0,
    calories: float = 0,
    protein: float = 0,
    fat: float = 0,
    carbs: float = 0,
    extra_water: int = 0,
    log_date: Optional[str] = None,
) -> None:
    target_date = log_date or date.today().isoformat()
    now = _now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO daily_logs (
                user_id, log_date, log_type, item_name,
                amount, calories, protein, fat, carbs, extra_water, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, target_date, log_type, item_name, amount, calories, protein, fat, carbs, extra_water, now),
        )


def get_daily_summary(user_id: int, log_date: Optional[str] = None) -> Dict[str, Any]:
    target_date = log_date or date.today().isoformat()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT log_type, item_name, amount, calories, protein, fat, carbs, extra_water
            FROM daily_logs
            WHERE user_id = ? AND log_date = ?
            ORDER BY id ASC
            """,
            (user_id, target_date),
        ).fetchall()

    water = 0.0
    calories_in = 0.0
    protein = 0.0
    fat = 0.0
    carbs = 0.0
    calories_burned = 0.0
    extra_water = 0
    foods: List[Dict[str, Any]] = []
    workouts: List[Dict[str, Any]] = []

    for r in rows:
        ltype = r["log_type"]
        if ltype == "water":
            water += r["amount"]
        elif ltype == "food":
            calories_in += r["calories"]
            protein += r["protein"]
            fat += r["fat"]
            carbs += r["carbs"]
            foods.append({"name": r["item_name"], "calories": r["calories"]})
        elif ltype == "workout":
            calories_burned += r["calories"]
            extra_water += r["extra_water"]
            workouts.append({"name": r["item_name"], "minutes": r["amount"], "calories": r["calories"]})

    return {
        "date": target_date,
        "water": int(water),
        "calories_in": round(calories_in),
        "protein": round(protein, 1),
        "fat": round(fat, 1),
        "carbs": round(carbs, 1),
        "calories_burned": round(calories_burned),
        "extra_water": int(extra_water),
        "foods": foods,
        "workouts": workouts,
    }


def get_weekly_stats(user_id: int, days: int = 7) -> List[Dict[str, Any]]:
    start_date = (date.today() - timedelta(days=days - 1)).isoformat()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                log_date,
                SUM(CASE WHEN log_type = 'water' THEN amount ELSE 0 END) AS water,
                SUM(CASE WHEN log_type = 'food' THEN calories ELSE 0 END) AS calories_in,
                SUM(CASE WHEN log_type = 'workout' THEN calories ELSE 0 END) AS calories_burned
            FROM daily_logs
            WHERE user_id = ? AND log_date >= ?
            GROUP BY log_date
            ORDER BY log_date DESC
            """,
            (user_id, start_date),
        ).fetchall()
    return [dict(r) for r in rows]


def log_event(user_id: int, event_name: str, properties: Optional[Dict[str, Any]] = None) -> None:
    props_json = json.dumps(properties or {}, ensure_ascii=False)
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO events (user_id, event_name, properties, created_at) VALUES (?, ?, ?, ?)",
            (user_id, event_name, props_json, _now_iso()),
        )