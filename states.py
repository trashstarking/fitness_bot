from aiogram.fsm.state import State, StatesGroup

class ProfileSetup(StatesGroup):
    weight = State()    # ждем ввод веса
    height = State()    # ждем ввод роста
    age = State()       # ждем ввод возраста
    activity = State()  # ждем ввод активности

class FoodLog(StatesGroup):
    waiting_for_grams = State() # ждем ввод граммовок