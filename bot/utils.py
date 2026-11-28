import asyncio
import base64
import json
import logging
import re
from typing import Any, Dict, Optional
import aiohttp
from bot.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

WORKOUT_MET = {
    "walking": ("Ходьба", 3.8),
    "running": ("Бег", 9.0),
    "strength": ("Силовая тренировка", 5.5),
    "cycling": ("Велосипед", 7.0),
    "cardio": ("Кардио / Йога", 4.5),
}


def calculate_water_goal(weight: float, activity_minutes: int) -> int:
    base = weight * 30
    activity_add = (activity_minutes // 30) * 400
    return int(round(base + activity_add))


def calculate_calorie_goal(
    gender: str,
    weight: float,
    height: float,
    age: int,
    activity_minutes: int,
    goal: str,
) -> int:
    # Формула Миффлина — Сан-Жеора
    gender_offset = 5 if gender == "male" else -161
    bmr = 10 * weight + 6.25 * height - 5 * age + gender_offset
    daily_base = bmr * 1.2 + activity_minutes * 5

    goal_delta = {"lose": -350, "maintain": 0, "gain": 350}.get(goal, 0)
    return max(1200, int(round(daily_base + goal_delta)))


def calculate_workout_burn(workout_key: str, minutes: int, weight: float) -> int:
    _, met = WORKOUT_MET.get(workout_key, ("Тренировка", 5.0))
    # Стандартная формула расхода через MET: MET * вес(кг) * часы
    return max(10, int(round(met * weight * (minutes / 60))))


def make_progress_bar(current: float, goal: float, length: int = 10) -> str:
    if goal <= 0:
        return "░" * length
    ratio = min(1.0, max(0.0, current / goal))
    filled = int(round(ratio * length))
    return "▓" * filled + "░" * (length - filled)


def _extract_json(raw_text: str) -> Optional[Dict[str, Any]]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        return None

    try:
        data = json.loads(match.group(0))
        return {
            "name": str(data.get("name", "Блюдо")).strip()[:100],
            "calories": max(0.0, float(data.get("calories", 0))),
            "protein": max(0.0, float(data.get("protein", 0))),
            "fat": max(0.0, float(data.get("fat", 0))),
            "carbs": max(0.0, float(data.get("carbs", 0))),
        }
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


async def analyze_food_with_llm(
    text: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
) -> Optional[Dict[str, Any]]:
    if not LLM_API_KEY:
        logging.warning("LLM_API_KEY не задан — пропуск анализа через LLM.")
        return None

    system_prompt = (
        "Ты нутрициолог. Оцени калорийность и БЖУ еды по описанию и/или фотографии. "
        "Если вес не указан, оценивай стандартную среднюю порцию. "
        "Отвечай СТРОГО одним JSON-объектом на русском языке без пояснений и лишнего текста:\n"
        '{"name": "короткое название блюда", "calories": 350, "protein": 20, "fat": 12, "carbs": 35}'
    )

    user_content: Any
    if image_bytes:
        b64_img = base64.b64encode(image_bytes).decode("utf-8")
        caption = text.strip() if text else "Оцени блюдо и его примерный вес по фотографии."
        user_content = [
            {"type": "text", "text": caption},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}},
        ]
    else:
        user_content = f"Оцени калории и БЖУ для: {text}"

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.2,
        "max_tokens": 300,
    }

    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/fitness-tracker-bot",
        "X-Title": "Fitness Tracker Bot",
    }

    timeout = aiohttp.ClientTimeout(total=35)

    for attempt in range(2):
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(LLM_BASE_URL, headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        resp_json = await resp.json()
                        choices = resp_json.get("choices") or []
                        if not choices:
                            return None
                        content = choices[0]["message"].get("content", "")
                        parsed = _extract_json(content)
                        if parsed and parsed["calories"] > 0:
                            return parsed
                        logging.warning(f"LLM вернул невалидный JSON: {content}")
                        return None

                    err_text = await resp.text()
                    logging.warning(f"LLM API status {resp.status}: {err_text[:300]}")
                    if resp.status in (429, 500, 502, 503) and attempt == 0:
                        await asyncio.sleep(1.5)
                        continue
                    return None
        except Exception as e:
            logging.error(f"Ошибка запроса к LLM: {e}")
            if attempt == 0:
                await asyncio.sleep(1.0)

    return None