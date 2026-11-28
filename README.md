# fitness tracker bot

telegram-бот для учета воды, питания и тренировок с оценкой калорий и бжу по тексту и фото еды. события пользователей сохраняются в sqlite для анализа воронки и удержания.

бот в telegram: https://t.me/fitness_track_kcal_bot (отвечает, когда запущен локальный сервер).

для самостоятельного тестирования можно развернуть проект локально со своими ключами (инструкция ниже).

## структура проекта

- `main.py` - точка входа для запуска бота
- `bot/` - обработчики, fsm-состояния, клавиатуры, работа с sqlite и llm api
- `analytics/seed_demo_data.py` - генератор тестовой базы (`demo_bot.db`) на 250 пользователей за 30 дней
- `analytics/analytics.sql` - sql-запросы для воронки онбординга, ttv, retention (d1, d3, d7) и сравнения сегментов
- `analytics/dashboard.py` - дашборд на streamlit и plotly для просмотра метрик

## стек

- бот: python 3.10+, aiogram 3, aiohttp, sqlite, python-dotenv, docker
- аналитика: sql (cte, оконные функции, `json_extract`), pandas, plotly, streamlit

## локальный запуск бота

1. установите зависимости:

~~~bash
pip install -r requirements.txt
~~~

2. создайте файл `.env` по образцу `.env.example` и впишите туда токен от `@botfather` и ключ llm api (например, openrouter).

3. запустите бота из корня проекта:

~~~bash
python main.py
~~~

## запуск аналитики

для проверки дашборда без накопленной истории можно сгенерировать тестовую базу:

~~~bash
pip install -r requirements-analytics.txt
python analytics/seed_demo_data.py
streamlit run analytics/dashboard.py
~~~

в боковом меню дашборда можно переключаться между тестовой базой (`demo_bot.db`) и локальной базой бота (`bot.db`).
