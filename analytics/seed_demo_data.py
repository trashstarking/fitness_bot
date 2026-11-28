import json
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone

DEMO_DB_PATH = "demo_bot.db"
random.seed(42)


def init_demo_db(conn: sqlite3.Connection) -> None:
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
            log_type TEXT NOT NULL,
            item_name TEXT NOT NULL,
            amount REAL DEFAULT 0,
            calories REAL DEFAULT 0,
            protein REAL DEFAULT 0,
            fat REAL DEFAULT 0,
            carbs REAL DEFAULT 0,
            extra_water INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            event_name TEXT NOT NULL,
            properties TEXT,
            created_at TEXT NOT NULL
        );
        """
    )


def add_event(events_buf, uid, name, props, dt):
    events_buf.append((uid, name, json.dumps(props, ensure_ascii=False), dt.isoformat()))


def generate_demo_data(n_users: int = 250, days_back: int = 30) -> None:
    if os.path.exists(DEMO_DB_PATH):
        os.remove(DEMO_DB_PATH)

    conn = sqlite3.connect(DEMO_DB_PATH)
    init_demo_db(conn)

    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    users_buf = []
    logs_buf = []
    events_buf = []

    sample_foods = [
        ("Овсянка с ягодами", 320, 10, 8, 52),
        ("Куриная грудка с гречкой", 460, 42, 9, 48),
        ("Борщ со сметаной", 290, 14, 11, 32),
        ("Омлет из 3 яиц", 340, 22, 25, 3),
        ("Творог 5% с бананом", 280, 24, 9, 25),
        ("Латте на овсяном", 160, 4, 6, 22),
        ("Салат Цезарь с курицей", 410, 28, 22, 20),
    ]
    sample_workouts = [("Ходьба", 40, 180), ("Бег", 30, 320), ("Силовая тренировка", 45, 290), ("Велосипед", 35, 260)]

    steps = ["gender", "weight", "height", "age", "activity"]
    step_drop_probs = [0.06, 0.08, 0.05, 0.04, 0.05]

    for i in range(1, n_users + 1):
        uid = 100000 + i
        join_offset_days = random.randint(0, days_back - 1)
        start_dt = (now - timedelta(days=join_offset_days)).replace(
            hour=random.randint(7, 21), minute=random.randint(0, 50)
        )
        t = start_dt
        add_event(events_buf, uid, "bot_started", {}, t)

        # Начал ли онбординг
        if random.random() > 0.88:
            continue
        t += timedelta(seconds=random.randint(10, 40))
        add_event(events_buf, uid, "profile_setup_started", {"source": "button"}, t)

        dropped = False
        for step, drop_p in zip(steps, step_drop_probs):
            t += timedelta(seconds=random.randint(12, 45))
            if random.random() < drop_p:
                add_event(events_buf, uid, "action_cancelled", {"state": f"ProfileSetup:{step}"}, t)
                dropped = True
                break
            add_event(events_buf, uid, "profile_step", {"step": step}, t)

        if dropped:
            continue

        # Завершил профиль
        t += timedelta(seconds=random.randint(10, 30))
        gender = random.choice(["male", "female"])
        weight = round(random.uniform(52, 98), 1)
        height = random.randint(158, 190)
        age = random.randint(20, 45)
        activity = random.choice([20, 30, 45, 60])
        goal = random.choice(["lose", "maintain", "gain"])
        water_goal = int(weight * 30 + (activity // 30) * 400)
        calorie_goal = random.randint(1700, 2600)

        users_buf.append(
            (uid, gender, weight, height, age, activity, goal, water_goal, calorie_goal, t.isoformat(), t.isoformat())
        )
        add_event(events_buf, uid, "profile_completed", {"goal": goal}, t)

        # Сегмент пользователя: любит фото или только текст, и базовый уровень удержания
        prefers_photo = random.random() < 0.42
        activated = random.random() < 0.82
        if not activated:
            continue

        # Активность по дням с момента регистрации
        base_retention = 0.58 if prefers_photo else 0.38
        for day_idx in range(0, join_offset_days + 1):
            if day_idx > 0:
                prob_active = base_retention * (0.86 ** (day_idx - 1))
                if random.random() > max(0.08, prob_active):
                    continue

            day_dt = (start_dt + timedelta(days=day_idx)).replace(hour=random.randint(8, 19))
            if day_idx == 0:
                day_dt = t + timedelta(minutes=random.randint(1, 15))
            log_date_str = day_dt.date().isoformat()

            # Вода (1-4 раза за день)
            for _ in range(random.randint(1, 4)):
                w_dt = day_dt + timedelta(minutes=random.randint(5, 300))
                amt = random.choice([200, 300, 500])
                logs_buf.append((uid, log_date_str, "water", "Вода", amt, 0, 0, 0, 0, 0, w_dt.isoformat()))
                add_event(events_buf, uid, "water_logged", {"amount": amt, "source": "quick_button"}, w_dt)

            # Еда (1-3 раза за день)
            for _ in range(random.randint(1, 3)):
                f_dt = day_dt + timedelta(minutes=random.randint(10, 420))
                mode = "photo" if (prefers_photo and random.random() < 0.75) else "text"
                add_event(events_buf, uid, "food_analysis_started", {"mode": mode}, f_dt)

                fail_prob = 0.14 if mode == "photo" else 0.08
                f_dt_res = f_dt + timedelta(seconds=random.randint(2, 6))
                if random.random() < fail_prob:
                    add_event(events_buf, uid, "food_analysis_failed", {"mode": mode}, f_dt_res)
                    if random.random() < 0.55:
                        kcal = random.randint(250, 600)
                        logs_buf.append((uid, log_date_str, "food", "Приём пищи", 0, kcal, 0, 0, 0, 0, f_dt_res.isoformat()))
                        add_event(events_buf, uid, "food_logged", {"source": "manual", "calories": kcal}, f_dt_res)
                    else:
                        add_event(events_buf, uid, "action_cancelled", {"flow": "food"}, f_dt_res)
                else:
                    fname, kcal, p, f, c = random.choice(sample_foods)
                    add_event(events_buf, uid, "food_analysis_success", {"mode": mode, "calories": kcal}, f_dt_res)
                    if random.random() < 0.92:
                        logs_buf.append((uid, log_date_str, "food", fname, 0, kcal, p, f, c, 0, f_dt_res.isoformat()))
                        add_event(events_buf, uid, "food_logged", {"source": f"llm_{mode}", "calories": kcal}, f_dt_res)

            # Тренировка (~35% активных дней)
            if random.random() < 0.35:
                wk_dt = day_dt + timedelta(minutes=random.randint(30, 360))
                wname, mins, burned = random.choice(sample_workouts)
                extra_w = (mins // 30) * 250
                logs_buf.append((uid, log_date_str, "workout", wname, mins, burned, 0, 0, 0, extra_w, wk_dt.isoformat()))
                add_event(events_buf, uid, "workout_logged", {"type": wname, "minutes": mins, "burned": burned}, wk_dt)

            # Проверка прогресса
            if random.random() < 0.65:
                add_event(events_buf, uid, "progress_checked", {}, day_dt + timedelta(minutes=random.randint(20, 480)))

    conn.executemany(
        "INSERT INTO users VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        users_buf,
    )
    conn.executemany(
        """
        INSERT INTO daily_logs (
            user_id, log_date, log_type, item_name, amount, calories, protein, fat, carbs, extra_water, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        logs_buf,
    )
    conn.executemany(
        "INSERT INTO events (user_id, event_name, properties, created_at) VALUES (?, ?, ?, ?)",
        events_buf,
    )
    conn.commit()
    conn.close()
    print(f"Готово! Создана база {DEMO_DB_PATH}: {len(users_buf)} профилей, {len(logs_buf)} логов, {len(events_buf)} событий.")


if __name__ == "__main__":
    generate_demo_data()