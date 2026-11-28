-- ============================================================================
-- 1. ВОРОНКА ОНБОРДИНГА (Onboarding Funnel)
-- Считаем уникальных пользователей на каждом шаге и конверсию от старта
-- ============================================================================
WITH user_funnel AS (
    SELECT
        user_id,
        MAX(CASE WHEN event_name = 'bot_started' THEN 1 ELSE 0 END) AS s1_start,
        MAX(CASE WHEN event_name = 'profile_setup_started' THEN 1 ELSE 0 END) AS s2_setup_started,
        MAX(CASE WHEN event_name = 'profile_step' AND json_extract(properties, '$.step') = 'gender' THEN 1 ELSE 0 END) AS s3_gender,
        MAX(CASE WHEN event_name = 'profile_step' AND json_extract(properties, '$.step') = 'weight' THEN 1 ELSE 0 END) AS s4_weight,
        MAX(CASE WHEN event_name = 'profile_completed' THEN 1 ELSE 0 END) AS s5_profile_done,
        MAX(CASE WHEN event_name IN ('water_logged', 'food_logged', 'workout_logged') THEN 1 ELSE 0 END) AS s6_activated
    FROM events
    GROUP BY user_id
)
SELECT
    SUM(s1_start) AS total_started,
    SUM(s2_setup_started) AS setup_started,
    SUM(s3_gender) AS step_gender,
    SUM(s4_weight) AS step_weight,
    SUM(s5_profile_done) AS profile_completed,
    SUM(s6_activated) AS activated_first_log,
    ROUND(100.0 * SUM(s5_profile_done) / NULLIF(SUM(s1_start), 0), 1) AS cr_to_profile_pct,
    ROUND(100.0 * SUM(s6_activated) / NULLIF(SUM(s1_start), 0), 1) AS cr_to_activation_pct
FROM user_funnel;


-- ============================================================================
-- 2. TIME TO VALUE (TTV) — время от /start до первого полезного лога (в минутах)
-- ============================================================================
WITH first_events AS (
    SELECT
        user_id,
        MIN(CASE WHEN event_name = 'bot_started' THEN created_at END) AS start_ts,
        MIN(CASE WHEN event_name IN ('water_logged', 'food_logged', 'workout_logged') THEN created_at END) AS first_log_ts
    FROM events
    GROUP BY user_id
    HAVING start_ts IS NOT NULL AND first_log_ts IS NOT NULL
)
SELECT
    COUNT(*) AS activated_users,
    ROUND(AVG((JULIANDAY(first_log_ts) - JULIANDAY(start_ts)) * 24 * 60), 2) AS avg_ttv_minutes
FROM first_events;


-- ============================================================================
-- 3. КОГОРТНЫЙ RETENTION (D1, D3, D7) ПО ДНЮ РЕГИСТРАЦИИ
-- ============================================================================
WITH cohorts AS (
    SELECT
        user_id,
        DATE(MIN(created_at)) AS cohort_date
    FROM events
    WHERE event_name = 'bot_started'
    GROUP BY user_id
),
activity AS (
    SELECT DISTINCT
        user_id,
        DATE(created_at) AS active_date
    FROM events
    WHERE event_name IN ('water_logged', 'food_logged', 'workout_logged', 'progress_checked')
),
cohort_activity AS (
    SELECT
        c.cohort_date,
        c.user_id,
        CAST(JULIANDAY(a.active_date) - JULIANDAY(c.cohort_date) AS INTEGER) AS day_num
    FROM cohorts c
    LEFT JOIN activity a ON c.user_id = a.user_id
)
SELECT
    COUNT(DISTINCT user_id) AS cohort_size,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN day_num = 1 THEN user_id END) / NULLIF(COUNT(DISTINCT user_id), 0), 1) AS d1_retention_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN day_num = 3 THEN user_id END) / NULLIF(COUNT(DISTINCT user_id), 0), 1) AS d3_retention_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN day_num = 7 THEN user_id END) / NULLIF(COUNT(DISTINCT user_id), 0), 1) AS d7_retention_pct
FROM cohort_activity;


-- ============================================================================
-- 4. КАЧЕСТВО ФИЧИ РАСПОЗНАВАНИЯ ЕДЫ (Текст vs Фото)
-- ============================================================================
SELECT
    json_extract(properties, '$.mode') AS input_mode,
    COUNT(CASE WHEN event_name = 'food_analysis_started' THEN 1 END) AS attempts,
    COUNT(CASE WHEN event_name = 'food_analysis_success' THEN 1 END) AS successes,
    COUNT(CASE WHEN event_name = 'food_analysis_failed' THEN 1 END) AS failures,
    ROUND(
        100.0 * COUNT(CASE WHEN event_name = 'food_analysis_success' THEN 1 END)
        / NULLIF(COUNT(CASE WHEN event_name = 'food_analysis_started' THEN 1 END), 0),
        1
    ) AS success_rate_pct
FROM events
WHERE event_name IN ('food_analysis_started', 'food_analysis_success', 'food_analysis_failed')
GROUP BY input_mode;


-- ============================================================================
-- 5. СРАВНЕНИЕ УДЕРЖАНИЯ: Фото-пользователи vs Текст-пользователи (Продуктовая гипотеза)
-- ============================================================================
WITH user_segments AS (
    SELECT
        user_id,
        DATE(MIN(CASE WHEN event_name = 'bot_started' THEN created_at END)) AS start_date,
        MAX(CASE WHEN event_name = 'food_logged' AND json_extract(properties, '$.source') = 'llm_photo' THEN 1 ELSE 0 END) AS uses_photo
    FROM events
    GROUP BY user_id
    HAVING start_date IS NOT NULL
),
user_days AS (
    SELECT
        s.user_id,
        s.uses_photo,
        CAST(JULIANDAY(DATE(e.created_at)) - JULIANDAY(s.start_date) AS INTEGER) AS day_num
    FROM user_segments s
    JOIN events e ON s.user_id = e.user_id
    WHERE e.event_name IN ('water_logged', 'food_logged', 'workout_logged')
)
SELECT
    CASE WHEN uses_photo = 1 THEN 'Photo Loggers' ELSE 'Text-Only Users' END AS segment,
    COUNT(DISTINCT user_id) AS users_count,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN day_num >= 3 THEN user_id END) / NULLIF(COUNT(DISTINCT user_id), 0), 1) AS retained_d3_plus_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN day_num >= 7 THEN user_id END) / NULLIF(COUNT(DISTINCT user_id), 0), 1) AS retained_d7_plus_pct
FROM user_days
GROUP BY uses_photo;