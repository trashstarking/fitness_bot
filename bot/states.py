from aiogram.fsm.state import State, StatesGroup


class ProfileSetup(StatesGroup):
    gender = State()
    weight = State()
    height = State()
    age = State()
    activity = State()
    goal = State()


class WaterLog(StatesGroup):
    waiting_custom_amount = State()


class FoodLog(StatesGroup):
    waiting_input = State()
    confirming = State()
    waiting_manual_kcal = State()


class WorkoutLog(StatesGroup):
    choosing_type = State()
    waiting_custom_type = State()
    choosing_minutes = State()
    waiting_custom_minutes = State()