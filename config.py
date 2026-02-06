import os
from dotenv import load_dotenv

# переменные окружения
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")

# FatSecret API
FATSECRET_CLIENT_ID = os.getenv("FATSECRET_CLIENT_ID")
FATSECRET_CLIENT_SECRET = os.getenv("FATSECRET_CLIENT_SECRET")

# бд в памяти (словарь)
# {user_id: {weight, height, age, activity, water_goal, calorie_goal, ...}}
users = {}