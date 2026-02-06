from aiogram import Router
from aiogram.types import Message
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from states import ProfileSetup, FoodLog
from config import users
from utils import calculate_water_goal, calculate_calorie_goal, search_food_fatsecret

router = Router()

# старт и помощь
@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "Привет! Я бот для фитнеса. Я умею считать норму воды и калорий.\n\n"
        "Начни с настройки профиля: /set_profile"
    )

@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "Список команд:\n"
        "/set_profile - Заполнить анкету (вес, рост...)\n"
        "/log_water <объем> - Добавить выпитую воду (в мл)\n"
        "/log_food <название> - Добавить съеденное (через FatSecret)\n"
        "/log_workout <тип> <минуты> - Записать тренировку\n"
        "/check_progress - Показать дневной прогресс"
    )

# настройка профиля (FSM)
@router.message(Command("set_profile"))
async def start_profile(message: Message, state: FSMContext):
    await message.answer("Введите ваш вес (в кг):")
    await state.set_state(ProfileSetup.weight)

@router.message(ProfileSetup.weight)
async def process_weight(message: Message, state: FSMContext):
    try:
        weight = float(message.text)
        if weight <= 0: raise ValueError
        await state.update_data(weight=weight)
        
        await message.answer("Введите ваш рост (в см):")
        await state.set_state(ProfileSetup.height)
    except ValueError:
        await message.answer("Пожалуйста, введите положительное число.")

@router.message(ProfileSetup.height)
async def process_height(message: Message, state: FSMContext):
    try:
        height = float(message.text)
        if height <= 0: raise ValueError
        await state.update_data(height=height)
        
        await message.answer("Введите ваш возраст:")
        await state.set_state(ProfileSetup.age)
    except ValueError:
        await message.answer("Введите корректное число.")

@router.message(ProfileSetup.age)
async def process_age(message: Message, state: FSMContext):
    try:
        age = int(message.text)
        if age <= 0: raise ValueError
        await state.update_data(age=age)
        
        await message.answer("Сколько минут в день вы активны (тренировки, ходьба)?")
        await state.set_state(ProfileSetup.activity)
    except ValueError:
        await message.answer("Введите целое число.")

@router.message(ProfileSetup.activity)
async def process_activity(message: Message, state: FSMContext):
    try:
        activity = int(message.text)
        if activity < 0: raise ValueError
        # Сохраняем данные во временное хранилище
        data = await state.get_data()
        
        # рассчитываем цели
        water_goal = calculate_water_goal(data['weight'], activity)
        calorie_goal = calculate_calorie_goal(data['weight'], data['height'], data['age'], activity)
        
        # сохраняем в "бд" (словарь users)
        user_id = message.from_user.id
        users[user_id] = {
            "weight": data['weight'],
            "height": data['height'],
            "age": data['age'],
            "activity": activity,
            "water_goal": water_goal,
            "calorie_goal": calorie_goal,
            "logged_water": 0,
            "logged_calories": 0,
            "burned_calories": 0
        }
        
        await message.answer(
            f"✅ Профиль настроен!\n\n"
            f"🎯 Твои цели на день:\n"
            f"💧 Вода: {water_goal} мл\n"
            f"🔥 Калории: {calorie_goal} ккал"
        )
        await state.clear()
        
    except ValueError:
        await message.answer("Введите целое число минут.")

# лог воды
@router.message(Command("log_water"))
async def log_water(message: Message):
    user_id = message.from_user.id
    if user_id not in users:
        await message.answer("Сначала заполните профиль: /set_profile")
        return

    try:
        # Пример: /log_water 250
        amount = int(message.text.split()[1])
        if amount <= 0: raise ValueError
        
        users[user_id]["logged_water"] += amount
        current = users[user_id]["logged_water"]
        goal = users[user_id]["water_goal"]
        left = max(0, goal - current)
        
        await message.answer(f"🥤 Добавлено: {amount} мл.\nВсего выпито: {current} мл.\nОсталось до цели: {left} мл.")
    except (IndexError, ValueError):
        await message.answer("Используйте формат: /log_water 250")

# лог тренировок
@router.message(Command("log_workout"))
async def log_workout(message: Message):
    user_id = message.from_user.id
    if user_id not in users:
        await message.answer("Сначала заполните профиль: /set_profile")
        return

    try:
        # Пример: /log_workout бег 30
        args = message.text.split()
        if len(args) < 3: raise ValueError
        
        w_type = args[1] # тип
        minutes = int(args[2]) # время
        
        # Расчет: 10 ккал/мин (усредненно для тренировки)
        burned = minutes * 10
        users[user_id]["burned_calories"] += burned
        
        # Доп. вода: 200 мл за 30 мин тренировки
        extra_water = (minutes // 30) * 200
        # Добавляем к цели, так как потребность выросла
        users[user_id]["water_goal"] += extra_water
        
        await message.answer(
            f"🏃‍♂️ Тренировка ({w_type}, {minutes} мин) учтена.\n"
            f"🔥 Сожжено: {burned} ккал.\n"
            f"💧 Норма воды увеличена на {extra_water} мл (попей воды!)."
        )
    except ValueError:
        await message.answer("Используйте формат: /log_workout бег 30")

# лог еды (2 шага)
@router.message(Command("log_food"))
async def log_food_step1(message: Message, state: FSMContext):
    user_id = message.from_user.id
    if user_id not in users:
        await message.answer("Сначала заполните профиль: /set_profile")
        return

    # пример: /log_food банан
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Введите название продукта. Пример: /log_food яблоко")
        return
    
    product_name = args[1]
    await message.answer("🔎 Ищу в базе FatSecret...")
    
    food_info = search_food_fatsecret(product_name)
    
    if not food_info:
        await message.answer("Не удалось найти продукт. Попробуйте другое название (лучше на английском, но русский тоже понимает).")
        return

    # сохраняем данные о найденном продукте во временную память
    await state.update_data(
        food_name=food_info['name'],
        cals_per_100=food_info['calories_per_100g']
    )
    
    await message.answer(
        f"Найдено: {food_info['name']}\n"
        f"Калорийность: {food_info['calories_per_100g']} ккал на 100г.\n"
        f"👇 Введите вес порции в граммах:"
    )
    # режим ожидания цифры
    await state.set_state(FoodLog.waiting_for_grams)

@router.message(FoodLog.waiting_for_grams)
async def log_food_step2(message: Message, state: FSMContext):
    user_id = message.from_user.id
    try:
        grams = float(message.text)
        if grams <= 0: raise ValueError
        
        data = await state.get_data()
        cals_per_100 = data['cals_per_100']
        food_name = data['food_name']
        
        # считаем итоговые калории
        total_cals = (cals_per_100 * grams) / 100
        users[user_id]["logged_calories"] += total_cals
        
        await message.answer(
            f"🍽 Добавлено: {food_name} ({grams} г).\n"
            f"➕ {total_cals:.1f} ккал."
        )
        # сбрасываем состояние
        await state.clear()
        
    except ValueError:
        await message.answer("Пожалуйста, введите вес в граммах (число).")

# прогресс
@router.message(Command("check_progress"))
async def check_progress(message: Message):
    user_id = message.from_user.id
    if user_id not in users:
        await message.answer("Профиль не найден.")
        return
    
    u = users[user_id]
    
    water_left = max(0, u['water_goal'] - u['logged_water'])
    
    # формула баланса: (Цель + Сожженное) - Съеденное
    # проще съеденное из (Цель + Сожженное)
    daily_limit = u['calorie_goal'] + u['burned_calories']
    cals_left = daily_limit - u['logged_calories']
    
    await message.answer(
        f"📊 **Твой прогресс за сегодня:**\n\n"
        f"💧 **Вода:**\n"
        f"Выпито: {u['logged_water']} / {u['water_goal']} мл\n"
        f"Осталось: {water_left} мл\n\n"
        f"🔥 **Калории:**\n"
        f"Съедено: {int(u['logged_calories'])} ккал\n"
        f"Расход (база + спорт): {int(daily_limit)} ккал\n"
        f"Баланс: {int(cals_left)} ккал (можно еще съесть)"
    )