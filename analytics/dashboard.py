import os
import sqlite3
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Fitness Bot — Product Analytics", page_icon="📊", layout="wide")

st.title("Продуктовая аналитика Telegram-бота «Фитнес-трекер»")

# Выбор базы данных в сайдбаре
available_dbs = [db for db in ["demo_bot.db", "bot.db"] if os.path.exists(db)]
if not available_dbs:
    st.error("Не найдено ни одной базы данных (`demo_bot.db` или `bot.db`). Сначала запусти `python seed_demo_data.py` или бота.")
    st.stop()

selected_db = st.sidebar.selectbox(
    "Источник данных",
    available_dbs,
    format_func=lambda x: "🧪 Демо-когорта (demo_bot.db)" if x == "demo_bot.db" else "📱 Моя реальная база (bot.db)",
)

if selected_db == "demo_bot.db":
    st.caption("Режим: синтетическая когорта из 250 пользователей за 30 дней для демонстрации продуктовых метрик.")
else:
    st.caption("Режим: реальные события из локального бота (`bot.db`).")


@st.cache_data(ttl=10)
def load_tables(db_path: str):
    with sqlite3.connect(db_path) as conn:
        events = pd.read_sql_query("SELECT * FROM events", conn)
        logs = pd.read_sql_query("SELECT * FROM daily_logs", conn)
        users = pd.read_sql_query("SELECT * FROM users", conn)
    if not events.empty:
        events["created_at"] = pd.to_datetime(events["created_at"], format="ISO8601")
        events["event_date"] = events["created_at"].dt.date
    return events, logs, users


events_df, logs_df, users_df = load_tables(selected_db)

if events_df.empty:
    st.warning("Таблица событий пока пуста. Потыкай бота или сгенерируй демо-данные через `python seed_demo_data.py`.")
    st.stop()

# ==================== KPI МЕТРИКИ ====================
total_started = events_df.loc[events_df["event_name"] == "bot_started", "user_id"].nunique()
profile_done = events_df.loc[events_df["event_name"] == "profile_completed", "user_id"].nunique()
activated_users = events_df.loc[
    events_df["event_name"].isin(["water_logged", "food_logged", "workout_logged"]), "user_id"
].nunique()

cr_profile = (profile_done / total_started * 100) if total_started else 0.0
cr_activation = (activated_users / total_started * 100) if total_started else 0.0

# Retention & Stickiness
starts = (
    events_df[events_df["event_name"] == "bot_started"]
    .groupby("user_id")["event_date"]
    .min()
    .rename("cohort_date")
)
act_events = events_df[events_df["event_name"].isin(["water_logged", "food_logged", "workout_logged", "progress_checked"])]
merged = act_events[["user_id", "event_date"]].drop_duplicates().merge(starts, on="user_id", how="inner")
merged["day_num"] = (pd.to_datetime(merged["event_date"]) - pd.to_datetime(merged["cohort_date"])).dt.days

d1_ret = (merged.loc[merged["day_num"] == 1, "user_id"].nunique() / total_started * 100) if total_started else 0.0
d7_ret = (merged.loc[merged["day_num"] == 7, "user_id"].nunique() / total_started * 100) if total_started else 0.0

# Средний DAU и WAU (за последние доступные дни)
dau_series = act_events.groupby("event_date")["user_id"].nunique()
avg_dau = dau_series.mean() if not dau_series.empty else 0.0
max_date = events_df["event_date"].max()
wau_mask = act_events["event_date"] >= (pd.to_datetime(max_date) - pd.Timedelta(days=6)).date()
wau = act_events.loc[wau_mask, "user_id"].nunique()
stickiness = (avg_dau / wau * 100) if wau else 0.0

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Всего стартов", f"{total_started}")
col2.metric("CR в профиль", f"{cr_profile:.1f}%")
col3.metric("CR в активацию", f"{cr_activation:.1f}%")
col4.metric("D1 / D7 Retention", f"{d1_ret:.1f}% / {d7_ret:.1f}%")
col5.metric("Stickiness (DAU/WAU)", f"{stickiness:.1f}%")

st.divider()

# ==================== ВОРОНКА ОНБОРДИНГА И DAU ====================
left, right = st.columns(2)

with left:
    st.subheader("🔽 Воронка онбординга и активации")
    props_series = events_df["properties"].fillna("{}")
    funnel_counts = [
        ("1. Старт (/start)", total_started),
        ("2. Начали анкету", events_df.loc[events_df["event_name"] == "profile_setup_started", "user_id"].nunique()),
        ("3. Заполнили пол", events_df.loc[(events_df["event_name"] == "profile_step") & props_series.str.contains('"gender"'), "user_id"].nunique()),
        ("4. Заполнили вес", events_df.loc[(events_df["event_name"] == "profile_step") & props_series.str.contains('"weight"'), "user_id"].nunique()),
        ("5. Завершили профиль", profile_done),
        ("6. Первый лог (Activation)", activated_users),
    ]
    f_df = pd.DataFrame(funnel_counts, columns=["Этап", "Пользователи"])
    fig_funnel = go.Figure(go.Funnel(y=f_df["Этап"], x=f_df["Пользователи"], textinfo="value+percent initial"))
    fig_funnel.update_layout(margin=dict(l=10, r=10, t=20, b=10), height=380)
    st.plotly_chart(fig_funnel)

with right:
    st.subheader("📈 Динамика DAU (активные пользователи)")
    if not dau_series.empty:
        dau_df = dau_series.reset_index()
        dau_df.columns = ["Дата", "DAU"]
        fig_dau = px.line(dau_df, x="Дата", y="DAU", markers=True)
        fig_dau.update_layout(margin=dict(l=10, r=10, t=20, b=10), height=380)
        st.plotly_chart(fig_dau)
    else:
        st.info("Недостаточно данных для графика DAU.")

st.divider()

# ==================== ГИПОТЕЗА ПРО ФОТО + КАЧЕСТВО РАСПОЗНАВАНИЯ ====================
col_a, col_b = st.columns(2)

with col_a:
    st.subheader("📸 Гипотеза: Retention фото-юзеров vs текст")
    photo_users = set(
        events_df.loc[
            (events_df["event_name"] == "food_logged") & events_df["properties"].str.contains('"llm_photo"', na=False),
            "user_id",
        ]
    )
    ret_rows = []
    for d in [0, 1, 3, 7, 14]:
        for seg_name, seg_filter in [("Фото + текст", True), ("Только текст", False)]:
            seg_users = [u for u in starts.index if (u in photo_users) == seg_filter]
            if not seg_users:
                continue
            retained = merged[(merged["user_id"].isin(seg_users)) & (merged["day_num"] == d)]["user_id"].nunique()
            ret_rows.append({"День": f"D{d}", "Сегмент": seg_name, "Retention (%)": round(retained / len(seg_users) * 100, 1)})

    if ret_rows:
        ret_df = pd.DataFrame(ret_rows)
        fig_ret = px.bar(ret_df, x="День", y="Retention (%)", color="Сегмент", barmode="group")
        fig_ret.update_layout(margin=dict(l=10, r=10, t=20, b=10), height=350)
        st.plotly_chart(fig_ret)
    else:
        st.info("Пока недостаточно дней для когортного сравнения.")

with col_b:
    st.subheader("🍽 Успешность распознавания еды (LLM)")
    food_ev = events_df[events_df["event_name"].isin(["food_analysis_started", "food_analysis_success", "food_analysis_failed"])].copy()
    if not food_ev.empty:
        food_ev["mode"] = food_ev["properties"].apply(lambda s: "Фото" if '"photo"' in str(s) else "Текст")
        summary_food = food_ev.groupby(["mode", "event_name"]).size().unstack(fill_value=0).reset_index()
        for col_name in ["food_analysis_started", "food_analysis_success", "food_analysis_failed"]:
            if col_name not in summary_food:
                summary_food[col_name] = 0
        summary_food["Success Rate (%)"] = (
            summary_food["food_analysis_success"] / summary_food["food_analysis_started"].replace(0, 1) * 100
        ).round(1)
        st.dataframe(
            summary_food[["mode", "food_analysis_started", "food_analysis_success", "food_analysis_failed", "Success Rate (%)"]].rename(
                columns={
                    "mode": "Режим",
                    "food_analysis_started": "Запросов",
                    "food_analysis_success": "Успешно",
                    "food_analysis_failed": "Ошибок",
                }
            ),
            hide_index=True,
        )

        # Выполнение целей по воде/калориям из daily_logs
        if not logs_df.empty and not users_df.empty:
            daily_agg = logs_df.groupby(["user_id", "log_date"]).agg(
                water=("amount", lambda s: s[logs_df.loc[s.index, "log_type"] == "water"].sum()),
                cals=("calories", lambda s: s[logs_df.loc[s.index, "log_type"] == "food"].sum()),
            ).reset_index().merge(users_df[["user_id", "water_goal", "calorie_goal"]], on="user_id", how="inner")
            if not daily_agg.empty:
                water_ok = (daily_agg["water"] >= daily_agg["water_goal"]).mean() * 100
                cals_ok = ((daily_agg["cals"] > 0) & (daily_agg["cals"] <= daily_agg["calorie_goal"] * 1.1)).mean() * 100
                st.markdown(f"**Закрытие цели по воде:** {water_ok:.1f}% активных дней  \n**Укладываются в норму калорий (+10%):** {cals_ok:.1f}% активных дней")
    else:
        st.info("Событий распознавания еды пока нет.")