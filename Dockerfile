# Используем официальный Python образ
FROM python:3.11-slim

# Устанавливаем рабочую директорию
WORKDIR /app

# Копируем файл зависимостей
COPY requirements.txt .

# Устанавливаем зависимости
RUN pip install --no-cache-dir -r requirements.txt

# Копируем приложение
COPY chat_cleaner.py .

# Создаем директорию для хранения сессий и результатов
RUN mkdir -p /data

# Устанавливаем рабочую директорию для данных
WORKDIR /data

# Копируем скрипт в /data для удобства
RUN cp /app/chat_cleaner.py /data/

# Запускаем приложение
CMD ["python", "/app/chat_cleaner.py"]
