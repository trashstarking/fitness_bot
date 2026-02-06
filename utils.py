import requests
import html

# рассчет нормы
def calculate_water_goal(weight, activity_minutes):
    base = weight * 30
    activity_add = (activity_minutes // 30) * 500
    return int(base + activity_add)

def calculate_calorie_goal(weight, height, age, activity_minutes):
    bmr = 10 * weight + 6.25 * height - 5 * age + 5
    activity_burn = activity_minutes * 5
    return int(bmr + activity_burn)

# поиск еды(OpenFoodFacts)
def search_food_fatsecret(query: str):
    url = "https://world.openfoodfacts.org/cgi/search.pl"
    params = {
        "search_terms": query,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 10  # сразу 10 продуктов, чтобы выбрать лучший
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            products = data.get('products', [])
            
            # перебираем найденные продукты
            for product in products:
                name = product.get('product_name')
                nutriments = product.get('nutriments', {})
                calories = nutriments.get('energy-kcal_100g')
                
                # проверка, что есть название и калории не равны None
                if name and calories is not None:
                    # очищаем название от лишних символов
                    clean_name = html.unescape(name)
                    
                    return {
                        "name": clean_name,
                        "calories_per_100g": float(calories)
                    }
            
            # если ничего не найдено, но список был
            if products:
                # возвращаем первый попавшийся (на всякий случай), но с 0 калорий
                first = products[0]
                return {
                    "name": html.unescape(first.get('product_name', 'Неизвестный продукт')),
                    "calories_per_100g": 0.0
                }
                
    except Exception as e:
        print(f"Ошибка OpenFoodFacts: {e}")
    
    return None