# используем легкий образ Python
FROM python:3.10-slim

# рабочая директория внутри контейнера
WORKDIR /app

# копируем файл зависимостей
COPY requirements.txt .

# устанавливаем зависимости
RUN pip install --no-cache-dir -r requirements.txt

# копируем все файлы проекта в контейнер
COPY . .

# команда для запуска бота
CMD ["python", "main.py"]