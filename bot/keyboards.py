from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="💧 Вода"), KeyboardButton(text="🍽 Еда")],
            [KeyboardButton(text="🏃 Тренировка"), KeyboardButton(text="📊 Прогресс")],
            [KeyboardButton(text="📈 За 7 дней"), KeyboardButton(text="⚙️ Профиль")],
        ],
        resize_keyboard=True,
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True,
    )


def start_profile_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Настроить профиль", callback_data="profile:start")]
        ]
    )


def profile_view_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить профиль", callback_data="profile:start")]
        ]
    )


def gender_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👨 Мужчина", callback_data="gender:male"),
                InlineKeyboardButton(text="👩 Женщина", callback_data="gender:female"),
            ]
        ]
    )


def goal_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📉 Похудение", callback_data="goal:lose")],
            [InlineKeyboardButton(text="⚖️ Поддержание веса", callback_data="goal:maintain")],
            [InlineKeyboardButton(text="📈 Набор массы", callback_data="goal:gain")],
        ]
    )


def water_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="+200 мл", callback_data="water:200"),
                InlineKeyboardButton(text="+300 мл", callback_data="water:300"),
                InlineKeyboardButton(text="+500 мл", callback_data="water:500"),
            ],
            [InlineKeyboardButton(text="✏️ Другой объём", callback_data="water:custom")],
        ]
    )


def food_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Записать", callback_data="food:confirm")],
            [InlineKeyboardButton(text="✏️ Ввести ккал вручную", callback_data="food:manual")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="food:cancel")],
        ]
    )


def workout_type_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🚶 Ходьба", callback_data="wtype:walking"),
                InlineKeyboardButton(text="🏃 Бег", callback_data="wtype:running"),
            ],
            [
                InlineKeyboardButton(text="🏋️ Силовая", callback_data="wtype:strength"),
                InlineKeyboardButton(text="🚴 Велосипед", callback_data="wtype:cycling"),
            ],
            [
                InlineKeyboardButton(text="🤸 Кардио / Йога", callback_data="wtype:cardio"),
                InlineKeyboardButton(text="✏️ Другое", callback_data="wtype:custom"),
            ],
        ]
    )


def workout_time_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="15 мин", callback_data="wtime:15"),
                InlineKeyboardButton(text="30 мин", callback_data="wtime:30"),
                InlineKeyboardButton(text="45 мин", callback_data="wtime:45"),
                InlineKeyboardButton(text="60 мин", callback_data="wtime:60"),
            ],
            [InlineKeyboardButton(text="✏️ Своё время", callback_data="wtime:custom")],
        ]
    )