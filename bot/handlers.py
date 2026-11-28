import html
from io import BytesIO
from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot.database import add_log, get_daily_summary, get_user, get_weekly_stats, log_event, upsert_user
from bot.keyboards import (
    cancel_kb,
    food_confirm_kb,
    gender_kb,
    goal_kb,
    main_menu_kb,
    profile_view_kb,
    start_profile_kb,
    water_kb,
    workout_time_kb,
    workout_type_kb,
)
from bot.states import FoodLog, ProfileSetup, WaterLog, WorkoutLog
from bot.utils import (
    WORKOUT_MET,
    analyze_food_with_llm,
    calculate_calorie_goal,
    calculate_water_goal,
    calculate_workout_burn,
    make_progress_bar,
)

router = Router()

GOAL_LABELS = {
    "lose": "📉 Похудение",
    "maintain": "⚖️ Поддержание",
    "gain": "📈 Набор массы",
}


def _parse_float(text: str) -> float:
    return float(text.strip().replace(",", "."))


async def _ensure_user(message: Message) -> bool:
    user = get_user(message.from_user.id)
    if not user:
        await message.answer(
            "Сначала нужно быстро настроить профиль (займёт 30 секунд):",
            reply_markup=start_profile_kb(),
        )
        return False
    return True


# ==================== СТАРТ, ОТМЕНА И ГЛАВНОЕ МЕНЮ ====================

@router.message(Command("start"), StateFilter("*"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    log_event(uid, "bot_started")
    user = get_user(uid)

    if user:
        await message.answer(
            "С возвращением! Выбирай действие на кнопках ниже 👇",
            reply_markup=main_menu_kb(),
        )
    else:
        await message.answer(
            "Привет! Я умный фитнес-трекер.\n"
            "💧 Считаю воду в 1 клик\n"
            "🍽 Оцениваю калории и БЖУ по тексту или <b>фото еды</b>\n"
            "🏃 Учитываю тренировки и строю статистику\n\n"
            "Нажми кнопку ниже, чтобы рассчитать твои нормы:",
            reply_markup=start_profile_kb(),
        )


@router.message(Command("cancel"), StateFilter("*"))
@router.message(F.text == "❌ Отмена", StateFilter("*"))
async def cmd_cancel(message: Message, state: FSMContext):
    current = await state.get_state()
    if current:
        log_event(message.from_user.id, "action_cancelled", {"state": current})
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_menu_kb())


# ==================== НАСТРОЙКА ПРОФИЛЯ ====================

@router.message(F.text == "⚙️ Профиль", StateFilter("*"))
@router.message(Command("set_profile"), StateFilter("*"))
async def show_or_start_profile(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    user = get_user(uid)

    if not user:
        log_event(uid, "profile_setup_started", {"source": "menu"})
        await message.answer("Выбери пол:", reply_markup=gender_kb())
        await state.set_state(ProfileSetup.gender)
        return

    gender_str = "Мужчина" if user["gender"] == "male" else "Женщина"
    goal_str = GOAL_LABELS.get(user["goal"], user["goal"])
    await message.answer(
        f"⚙️ <b>Твой профиль:</b>\n\n"
        f"Пол: {gender_str}\n"
        f"Вес: {user['weight']} кг | Рост: {user['height']} см | Возраст: {user['age']}\n"
        f"Активность в день: {user['activity']} мин\n"
        f"Цель: {goal_str}\n\n"
        f"🎯 <b>Дневные нормы:</b>\n"
        f"💧 Вода: {user['water_goal']} мл\n"
        f"🔥 Калории: {user['calorie_goal']} ккал",
        reply_markup=profile_view_kb(),
    )


@router.callback_query(F.data == "profile:start", StateFilter("*"))
async def cb_start_profile(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    log_event(callback.from_user.id, "profile_setup_started", {"source": "button"})
    await callback.message.answer("Выбери пол:", reply_markup=gender_kb())
    await state.set_state(ProfileSetup.gender)
    await callback.answer()


@router.callback_query(ProfileSetup.gender, F.data.startswith("gender:"))
async def process_gender(callback: CallbackQuery, state: FSMContext):
    gender = callback.data.split(":")[1]
    await state.update_data(gender=gender)
    log_event(callback.from_user.id, "profile_step", {"step": "gender"})
    await callback.message.edit_text(f"Пол: {'👨 Мужчина' if gender == 'male' else '👩 Женщина'}")
    await callback.message.answer("Введи вес (в кг, например 72.5):", reply_markup=cancel_kb())
    await state.set_state(ProfileSetup.weight)
    await callback.answer()


@router.message(ProfileSetup.gender)
async def fallback_gender(message: Message):
    await message.answer("Выбери пол кнопкой выше 👆 (или нажми «❌ Отмена»).", reply_markup=cancel_kb())


@router.message(ProfileSetup.weight)
async def process_weight(message: Message, state: FSMContext):
    try:
        weight = _parse_float(message.text)
        if not (25 <= weight <= 300):
            raise ValueError
        await state.update_data(weight=weight)
        log_event(message.from_user.id, "profile_step", {"step": "weight"})
        await message.answer("Введи рост (в см, например 178):", reply_markup=cancel_kb())
        await state.set_state(ProfileSetup.height)
    except ValueError:
        await message.answer("Введи корректный вес от 25 до 300 кг.")


@router.message(ProfileSetup.height)
async def process_height(message: Message, state: FSMContext):
    try:
        height = _parse_float(message.text)
        if not (100 <= height <= 250):
            raise ValueError
        await state.update_data(height=height)
        log_event(message.from_user.id, "profile_step", {"step": "height"})
        await message.answer("Введи возраст (полных лет):", reply_markup=cancel_kb())
        await state.set_state(ProfileSetup.age)
    except ValueError:
        await message.answer("Введи корректный рост от 100 до 250 см.")


@router.message(ProfileSetup.age)
async def process_age(message: Message, state: FSMContext):
    try:
        age = int(message.text.strip())
        if not (10 <= age <= 100):
            raise ValueError
        await state.update_data(age=age)
        log_event(message.from_user.id, "profile_step", {"step": "age"})
        await message.answer(
            "Сколько минут в день ты обычно активен (ходьба, спорт)?\n"
            "<i>Например: 30</i>",
            reply_markup=cancel_kb(),
        )
        await state.set_state(ProfileSetup.activity)
    except ValueError:
        await message.answer("Введи целое число от 10 до 100.")


@router.message(ProfileSetup.activity)
async def process_activity(message: Message, state: FSMContext):
    try:
        activity = int(message.text.strip())
        if not (0 <= activity <= 600):
            raise ValueError
        await state.update_data(activity=activity)
        log_event(message.from_user.id, "profile_step", {"step": "activity"})
        await message.answer("Выбери свою цель:", reply_markup=goal_kb())
        await state.set_state(ProfileSetup.goal)
    except ValueError:
        await message.answer("Введи целое число минут от 0 до 600.")


@router.callback_query(ProfileSetup.goal, F.data.startswith("goal:"))
async def process_goal(callback: CallbackQuery, state: FSMContext):
    goal = callback.data.split(":")[1]
    data = await state.get_data()

    water_goal = calculate_water_goal(data["weight"], data["activity"])
    calorie_goal = calculate_calorie_goal(
        gender=data["gender"],
        weight=data["weight"],
        height=data["height"],
        age=data["age"],
        activity_minutes=data["activity"],
        goal=goal,
    )

    uid = callback.from_user.id
    upsert_user(
        user_id=uid,
        gender=data["gender"],
        weight=data["weight"],
        height=data["height"],
        age=data["age"],
        activity=data["activity"],
        goal=goal,
        water_goal=water_goal,
        calorie_goal=calorie_goal,
    )
    log_event(uid, "profile_completed", {"goal": goal})
    await state.clear()

    await callback.message.edit_text(f"Цель: {GOAL_LABELS.get(goal, goal)}")
    await callback.message.answer(
        f"✅ <b>Профиль сохранён!</b>\n\n"
        f"🎯 Твои цели на день:\n"
        f"💧 Вода: <b>{water_goal} мл</b>\n"
        f"🔥 Калории: <b>{calorie_goal} ккал</b>\n\n"
        f"Используй кнопки меню ниже 👇",
        reply_markup=main_menu_kb(),
    )
    await callback.answer()


@router.message(ProfileSetup.goal)
async def fallback_goal(message: Message):
    await message.answer("Выбери цель кнопкой выше 👆 (или нажми «❌ Отмена»).", reply_markup=cancel_kb())


# ==================== ВОДА ====================

@router.message(F.text == "💧 Вода", StateFilter("*"))
async def menu_water(message: Message, state: FSMContext):
    await state.clear()
    if not await _ensure_user(message):
        return
    log_event(message.from_user.id, "water_menu_opened")
    await message.answer("💧 Сколько воды добавить?", reply_markup=water_kb())


@router.callback_query(F.data.startswith("water:"), StateFilter("*"))
async def cb_water(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    user = get_user(uid)
    if not user:
        await callback.answer("Сначала настрой профиль", show_alert=True)
        return

    action = callback.data.split(":")[1]
    if action == "custom":
        await state.set_state(WaterLog.waiting_custom_amount)
        await callback.message.answer("Введи объём воды в миллилитрах (например, 350):", reply_markup=cancel_kb())
        await callback.answer()
        return

    amount = int(action)
    add_log(uid, "water", "Вода", amount=amount)
    log_event(uid, "water_logged", {"amount": amount, "source": "quick_button"})

    summary = get_daily_summary(uid)
    goal = user["water_goal"] + summary["extra_water"]
    left = max(0, goal - summary["water"])
    bar = make_progress_bar(summary["water"], goal)

    await callback.message.edit_text(
        f"💧 <b>+{amount} мл добавлено!</b>\n"
        f"Сегодня: <b>{summary['water']} / {goal} мл</b>\n"
        f"[{bar}] Осталось: {left} мл"
    )
    await callback.answer("Записано!")


@router.message(WaterLog.waiting_custom_amount)
async def process_custom_water(message: Message, state: FSMContext):
    try:
        amount = int(message.text.strip())
        if not (10 <= amount <= 5000):
            raise ValueError
    except ValueError:
        await message.answer("Введи целое число от 10 до 5000 мл.")
        return

    uid = message.from_user.id
    user = get_user(uid)
    add_log(uid, "water", "Вода", amount=amount)
    log_event(uid, "water_logged", {"amount": amount, "source": "custom"})
    await state.clear()

    summary = get_daily_summary(uid)
    goal = user["water_goal"] + summary["extra_water"]
    left = max(0, goal - summary["water"])

    await message.answer(
        f"💧 <b>+{amount} мл добавлено!</b>\n"
        f"Сегодня: <b>{summary['water']} / {goal} мл</b> (осталось {left} мл)",
        reply_markup=main_menu_kb(),
    )


# ==================== ЕДА (ТЕКСТ И ФОТО) ====================

@router.message(F.text == "🍽 Еда", StateFilter("*"))
async def menu_food(message: Message, state: FSMContext):
    await state.clear()
    if not await _ensure_user(message):
        return
    await state.set_state(FoodLog.waiting_input)
    await message.answer(
        "🍽 <b>Что ты съел(а)?</b>\n\n"
        "Напиши в свободной форме (например: <i>«2 вареных яйца, тост и латте»</i>)\n"
        "или <b>просто отправь фото еды</b> (можно с подписью про вес).",
        reply_markup=cancel_kb(),
    )


async def _handle_food_analysis(message: Message, state: FSMContext) -> None:
    uid = message.from_user.id
    image_bytes = None
    text = message.caption if message.photo else message.text
    mode = "photo" if message.photo else "text"

    if not message.photo and (not text or not text.strip()):
        await message.answer("Отправь текстовое описание или фотографию еды.")
        return

    status_msg = await message.answer("🔎 Считаю калории и БЖУ...")
    log_event(uid, "food_analysis_started", {"mode": mode})

    if message.photo:
        buf = BytesIO()
        await message.bot.download(message.photo[-1].file_id, destination=buf)
        image_bytes = buf.getvalue()

    result = await analyze_food_with_llm(text=text, image_bytes=image_bytes)

    if not result:
        log_event(uid, "food_analysis_failed", {"mode": mode})
        fallback_name = (text.strip()[:80] if text else "Блюдо по фото")
        await state.update_data(food_name=fallback_name)
        await state.set_state(FoodLog.waiting_manual_kcal)
        await status_msg.edit_text(
            "⚠️ Не получилось автоматически распознать калорийность.\n"
            "Введи примерное количество <b>ккал</b> вручную (число) или нажми «❌ Отмена»."
        )
        return

    log_event(uid, "food_analysis_success", {"mode": mode, "calories": result["calories"]})
    await state.update_data(
        food_name=result["name"],
        calories=result["calories"],
        protein=result["protein"],
        fat=result["fat"],
        carbs=result["carbs"],
        food_source=f"llm_{mode}",
    )
    await state.set_state(FoodLog.confirming)

    safe_name = html.escape(result["name"])
    await status_msg.edit_text(
        f"🍽 <b>{safe_name}</b>\n\n"
        f"🔥 Калории: <b>{int(round(result['calories']))} ккал</b>\n"
        f"🥩 Белки: {result['protein']:.1f} г | "
        f"🥑 Жиры: {result['fat']:.1f} г | "
        f"🍞 Углеводы: {result['carbs']:.1f} г\n\n"
        f"Записать в дневник?",
        reply_markup=food_confirm_kb(),
    )


@router.message(FoodLog.waiting_input, F.photo | F.text)
async def process_food_input(message: Message, state: FSMContext):
    await _handle_food_analysis(message, state)


# Если пользователь просто кинул фотку в чат без нажатия кнопки "Еда"
@router.message(StateFilter(None), F.photo)
async def process_direct_photo(message: Message, state: FSMContext):
    if not await _ensure_user(message):
        return
    await _handle_food_analysis(message, state)


@router.callback_query(FoodLog.confirming, F.data == "food:confirm")
async def cb_food_confirm(callback: CallbackQuery, state: FSMContext):
    uid = callback.from_user.id
    user = get_user(uid)
    data = await state.get_data()

    add_log(
        user_id=uid,
        log_type="food",
        item_name=data["food_name"],
        calories=data["calories"],
        protein=data["protein"],
        fat=data["fat"],
        carbs=data["carbs"],
    )
    log_event(uid, "food_logged", {"source": data.get("food_source", "llm"), "calories": data["calories"]})
    await state.clear()

    summary = get_daily_summary(uid)
    daily_limit = user["calorie_goal"] + summary["calories_burned"]
    left = daily_limit - summary["calories_in"]

    safe_name = html.escape(data["food_name"])
    await callback.message.edit_text(
        f"✅ Записано: <b>{safe_name}</b> (+{int(round(data['calories']))} ккал)\n"
        f"Остаток на сегодня: <b>{left} ккал</b>"
    )
    await callback.message.answer("Готово! Что дальше?", reply_markup=main_menu_kb())
    await callback.answer("Добавлено!")


@router.callback_query(FoodLog.confirming, F.data == "food:manual")
async def cb_food_manual(callback: CallbackQuery, state: FSMContext):
    await state.set_state(FoodLog.waiting_manual_kcal)
    await callback.message.edit_text("✏️ Введи точное количество калорий (целое число ккал):")
    await callback.answer()


@router.callback_query(FoodLog.confirming, F.data == "food:cancel")
async def cb_food_cancel(callback: CallbackQuery, state: FSMContext):
    log_event(callback.from_user.id, "action_cancelled", {"flow": "food"})
    await state.clear()
    await callback.message.edit_text("❌ Запись еды отменена.")
    await callback.message.answer("Главное меню:", reply_markup=main_menu_kb())
    await callback.answer()


@router.message(FoodLog.waiting_manual_kcal)
async def process_manual_kcal(message: Message, state: FSMContext):
    try:
        kcal = _parse_float(message.text)
        if not (1 <= kcal <= 10000):
            raise ValueError
    except ValueError:
        await message.answer("Введи число ккал от 1 до 10000.")
        return

    uid = message.from_user.id
    user = get_user(uid)
    data = await state.get_data()
    food_name = data.get("food_name", "Приём пищи")

    add_log(user_id=uid, log_type="food", item_name=food_name, calories=kcal)
    log_event(uid, "food_logged", {"source": "manual", "calories": kcal})
    await state.clear()

    summary = get_daily_summary(uid)
    daily_limit = user["calorie_goal"] + summary["calories_burned"]
    left = daily_limit - summary["calories_in"]

    await message.answer(
        f"✅ Записано: <b>{html.escape(food_name)}</b> (+{int(round(kcal))} ккал)\n"
        f"Остаток на сегодня: <b>{left} ккал</b>",
        reply_markup=main_menu_kb(),
    )


# ==================== ТРЕНИРОВКА ====================

@router.message(F.text == "🏃 Тренировка", StateFilter("*"))
async def menu_workout(message: Message, state: FSMContext):
    await state.clear()
    if not await _ensure_user(message):
        return
    await state.set_state(WorkoutLog.choosing_type)
    await message.answer("🏃 Выбери тип тренировки:", reply_markup=workout_type_kb())


@router.callback_query(WorkoutLog.choosing_type, F.data.startswith("wtype:"))
async def cb_workout_type(callback: CallbackQuery, state: FSMContext):
    wtype = callback.data.split(":")[1]
    if wtype == "custom":
        await state.set_state(WorkoutLog.waiting_custom_type)
        await callback.message.answer("Напиши название тренировки (например, Плавание):", reply_markup=cancel_kb())
        await callback.answer()
        return

    label, _ = WORKOUT_MET[wtype]
    await state.update_data(workout_key=wtype, workout_label=label)
    await state.set_state(WorkoutLog.choosing_minutes)
    await callback.message.edit_text(f"🏃 <b>{label}</b> — сколько минут?", reply_markup=workout_time_kb())
    await callback.answer()


@router.message(WorkoutLog.waiting_custom_type)
async def process_custom_workout_type(message: Message, state: FSMContext):
    label = message.text.strip()[:50]
    if not label:
        await message.answer("Напиши название тренировки.")
        return
    await state.update_data(workout_key="custom", workout_label=label)
    await state.set_state(WorkoutLog.choosing_minutes)
    await message.answer(f"🏃 <b>{html.escape(label)}</b> — сколько минут?", reply_markup=workout_time_kb())


@router.callback_query(WorkoutLog.choosing_minutes, F.data.startswith("wtime:"))
async def cb_workout_time(callback: CallbackQuery, state: FSMContext):
    action = callback.data.split(":")[1]
    if action == "custom":
        await state.set_state(WorkoutLog.waiting_custom_minutes)
        await callback.message.answer("Введи длительность в минутах (например, 40):", reply_markup=cancel_kb())
        await callback.answer()
        return

    minutes = int(action)
    await _save_workout(callback.message, callback.from_user.id, minutes, state, edit=True)
    await callback.answer("Записано!")


@router.message(WorkoutLog.waiting_custom_minutes)
async def process_custom_workout_minutes(message: Message, state: FSMContext):
    try:
        minutes = int(message.text.strip())
        if not (1 <= minutes <= 600):
            raise ValueError
    except ValueError:
        await message.answer("Введи целое число минут от 1 до 600.")
        return

    await _save_workout(message, message.from_user.id, minutes, state, edit=False)


async def _save_workout(message: Message, uid: int, minutes: int, state: FSMContext, edit: bool) -> None:
    user = get_user(uid)
    data = await state.get_data()
    wkey = data.get("workout_key", "custom")
    wlabel = data.get("workout_label", "Тренировка")

    burned = calculate_workout_burn(wkey, minutes, user["weight"])
    extra_water = (minutes // 30) * 250

    add_log(
        user_id=uid,
        log_type="workout",
        item_name=wlabel,
        amount=minutes,
        calories=burned,
        extra_water=extra_water,
    )
    log_event(uid, "workout_logged", {"type": wlabel, "minutes": minutes, "burned": burned})
    await state.clear()

    text = (
        f"✅ <b>{html.escape(wlabel)} ({minutes} мин)</b> учтена!\n\n"
        f"🔥 Сожжено: <b>~{burned} ккал</b>\n"
        f"💧 Норма воды на сегодня увеличена на <b>+{extra_water} мл</b>"
    )
    if edit:
        await message.edit_text(text)
    else:
        await message.answer(text, reply_markup=main_menu_kb())


# ==================== ПРОГРЕСС И СТАТИСТИКА ====================

@router.message(F.text == "📊 Прогресс", StateFilter("*"))
@router.message(Command("check_progress"), StateFilter("*"))
async def menu_progress(message: Message, state: FSMContext):
    await state.clear()
    if not await _ensure_user(message):
        return

    uid = message.from_user.id
    user = get_user(uid)
    s = get_daily_summary(uid)
    log_event(uid, "progress_checked")

    water_goal = user["water_goal"] + s["extra_water"]
    water_left = max(0, water_goal - s["water"])
    water_bar = make_progress_bar(s["water"], water_goal)

    daily_limit = user["calorie_goal"] + s["calories_burned"]
    cals_left = daily_limit - s["calories_in"]
    cals_bar = make_progress_bar(s["calories_in"], daily_limit)

    lines = [
        f"📊 <b>Прогресс за сегодня ({s['date']}):</b>\n",
        f"💧 <b>Вода:</b> {s['water']} / {water_goal} мл",
        f"[{water_bar}] Осталось: {water_left} мл\n",
        f"🔥 <b>Калории:</b> {s['calories_in']} / {daily_limit} ккал",
        f"[{cals_bar}] Баланс: <b>{cals_left} ккал</b>",
        f"<i>(база {user['calorie_goal']} + спорт {s['calories_burned']})</i>\n",
        f"🍽 <b>БЖУ:</b> Б {s['protein']}г | Ж {s['fat']}г | У {s['carbs']}г",
    ]

    if s["foods"]:
        lines.append("\n<b>Сегодня съедено:</b>")
        for f_item in s["foods"][-6:]:
            lines.append(f"• {html.escape(f_item['name'])} — {int(round(f_item['calories']))} ккал")

    if s["workouts"]:
        lines.append("\n<b>Тренировки:</b>")
        for w_item in s["workouts"]:
            lines.append(
                f"• {html.escape(w_item['name'])} ({int(w_item['minutes'])} мин) — -{int(round(w_item['calories']))} ккал"
            )

    await message.answer("\n".join(lines), reply_markup=main_menu_kb())


@router.message(F.text == "📈 За 7 дней", StateFilter("*"))
async def menu_weekly(message: Message, state: FSMContext):
    await state.clear()
    if not await _ensure_user(message):
        return

    uid = message.from_user.id
    rows = get_weekly_stats(uid, days=7)
    log_event(uid, "weekly_stats_checked", {"active_days": len(rows)})

    if not rows:
        await message.answer("За последние 7 дней записей пока нет. Начни с воды или еды! 👇", reply_markup=main_menu_kb())
        return

    lines = [f"📈 <b>Статистика за последние 7 дней</b> (активных дней: {len(rows)}):\n"]
    for r in rows:
        lines.append(
            f"📅 <b>{r['log_date']}</b>: "
            f"💧 {int(r['water'])} мл | "
            f"🍽 {int(round(r['calories_in']))} ккал | "
            f"🏃 -{int(round(r['calories_burned']))} ккал"
        )

    await message.answer("\n".join(lines), reply_markup=main_menu_kb())