#!/usr/bin/env python3
"""
Telegram Chat Activity Analyzer
Находит участников чата, которые не проявляли активность (сообщения или реакции)
более заданного количества дней
"""

import os
import sys
from datetime import datetime, timedelta, timezone
from telethon import TelegramClient
from telethon.tl.types import User, Channel, Chat
from telethon.tl.functions.channels import GetParticipantsRequest
from telethon.tl.types import ChannelParticipantsSearch
import asyncio
from collections import defaultdict


class ChatCleaner:
    def __init__(self, api_id, api_hash, phone=None):
        self.api_id = api_id
        self.api_hash = api_hash
        self.phone = phone
        # Используем фиксированное имя сессии
        self.client = TelegramClient('telegram_session', api_id, api_hash)

    async def get_inactive_users(self, chat_id, days_threshold):
        """
        Получает список пользователей, которые не проявляли активность более days_threshold дней

        Args:
            chat_id: ID или username чата (например, @chatname или -1001234567890)
            days_threshold: Количество дней неактивности

        Returns:
            List of tuples: (user_id, username, first_name, last_name, last_activity_date)
        """
        # Если номер телефона не указан, Telethon запросит его интерактивно
        if self.phone:
            await self.client.start(phone=self.phone)
        else:
            await self.client.start()

        print(f"🔍 Анализирую чат: {chat_id}")
        print(f"📅 Порог неактивности: {days_threshold} дней\n")

        # Получаем информацию о чате
        chat = await self.client.get_entity(chat_id)
        print(f"✅ Чат найден: {getattr(chat, 'title', chat_id)}\n")

        # Дата отсчета (используем UTC timezone для корректного сравнения)
        threshold_date = datetime.now(timezone.utc) - timedelta(days=days_threshold)

        # Словарь для хранения последней активности каждого пользователя
        user_activity = defaultdict(lambda: None)

        # Получаем всех участников чата
        print("👥 Получаю список участников...")
        all_participants = []
        offset = 0
        limit = 100

        while True:
            try:
                participants = await self.client(GetParticipantsRequest(
                    chat,
                    ChannelParticipantsSearch(''),
                    offset,
                    limit,
                    hash=0
                ))
                if not participants.users:
                    break
                all_participants.extend(participants.users)
                offset += len(participants.users)
                print(f"  Загружено участников: {len(all_participants)}", end='\r')
            except Exception as e:
                print(f"\n⚠️  Ошибка при получении участников: {e}")
                break

        print(f"\n✅ Всего участников: {len(all_participants)}\n")

        # Инициализируем всех участников
        for user in all_participants:
            if isinstance(user, User) and not user.bot:
                user_activity[user.id] = {
                    'username': user.username,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'last_activity': None
                }

        # Анализируем историю сообщений
        print("📨 Анализирую историю сообщений...")
        print(f"⏱️  Ищу активность после {threshold_date.strftime('%Y-%m-%d %H:%M:%S UTC')}\n")
        message_count = 0
        batch_oldest_date = None
        stopped_early = False

        async for message in self.client.iter_messages(chat, limit=None):
            message_count += 1

            # Запоминаем дату самого старого сообщения в текущем батче
            batch_oldest_date = message.date

            # Каждые 100 сообщений проверяем, не достигли ли мы старых сообщений
            if message_count % 100 == 0:
                print(f"  Проанализировано: {message_count} сообщений | Текущая дата: {batch_oldest_date.strftime('%Y-%m-%d %H:%M')}", end='\r')

                # Если самое старое сообщение в батче старее порога, можно остановиться
                if batch_oldest_date < threshold_date:
                    print(f"\n⏹️  Достигнуты сообщения старше {days_threshold} дней - останавливаю сканирование")
                    stopped_early = True
                    break

            # Проверяем автора сообщения
            if message.sender_id and message.sender_id in user_activity:
                current_activity = user_activity[message.sender_id]['last_activity']
                if current_activity is None or message.date > current_activity:
                    user_activity[message.sender_id]['last_activity'] = message.date

            # Проверяем реакции на сообщение
            if message.reactions:
                for reaction in message.reactions.results:
                    if hasattr(message.reactions, 'recent_reactions') and message.reactions.recent_reactions:
                        for recent_reaction in message.reactions.recent_reactions:
                            user_id = recent_reaction.peer_id.user_id if hasattr(recent_reaction.peer_id, 'user_id') else None
                            if user_id and user_id in user_activity:
                                # Для реакций используем дату сообщения как приблизительную
                                current_activity = user_activity[user_id]['last_activity']
                                if current_activity is None or message.date > current_activity:
                                    user_activity[user_id]['last_activity'] = message.date

        if stopped_early:
            print(f"✅ Проанализировано сообщений: {message_count} (оптимизировано)\n")
        else:
            print(f"\n✅ Проанализировано сообщений: {message_count} (вся история)\n")

        # Фильтруем неактивных пользователей
        inactive_users = []
        for user_id, data in user_activity.items():
            last_activity = data['last_activity']

            # Если активности не было вообще или она была давно
            if last_activity is None or last_activity < threshold_date:
                inactive_users.append({
                    'user_id': user_id,
                    'username': data['username'],
                    'first_name': data['first_name'],
                    'last_name': data['last_name'],
                    'last_activity': last_activity
                })

        # Сортируем по дате последней активности (от самых неактивных)
        inactive_users.sort(key=lambda x: x['last_activity'] if x['last_activity'] else datetime.min)

        return inactive_users

    async def run(self, chat_id, days_threshold):
        """Запускает анализ и выводит результаты"""
        try:
            inactive_users = await self.get_inactive_users(chat_id, days_threshold)

            print("=" * 80)
            print(f"📊 РЕЗУЛЬТАТЫ АНАЛИЗА")
            print("=" * 80)
            print(f"Неактивных пользователей: {len(inactive_users)}\n")

            if inactive_users:
                print(f"{'ID':<12} {'Username':<20} {'Имя':<25} {'Последняя активность':<20}")
                print("-" * 80)

                for user in inactive_users:
                    user_id = user['user_id']
                    username = f"@{user['username']}" if user['username'] else "—"
                    name = f"{user['first_name'] or ''} {user['last_name'] or ''}".strip() or "—"
                    last_activity = user['last_activity'].strftime("%Y-%m-%d") if user['last_activity'] else "Никогда"

                    print(f"{user_id:<12} {username:<20} {name:<25} {last_activity:<20}")

                # Сохраняем в файл
                output_file = f"inactive_users_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(f"Неактивные пользователи чата (порог: {days_threshold} дней)\n")
                    f.write(f"Дата анализа: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                    f.write("=" * 80 + "\n\n")

                    for user in inactive_users:
                        f.write(f"ID: {user['user_id']}\n")
                        f.write(f"Username: @{user['username']}\n" if user['username'] else "Username: —\n")
                        f.write(f"Имя: {user['first_name'] or ''} {user['last_name'] or ''}\n")
                        f.write(f"Последняя активность: {user['last_activity'].strftime('%Y-%m-%d') if user['last_activity'] else 'Никогда'}\n")
                        f.write("-" * 80 + "\n")

                print(f"\n💾 Результаты сохранены в файл: {output_file}")
            else:
                print("✅ Все участники активны!")

        finally:
            await self.client.disconnect()


async def main():
    # Получаем параметры из переменных окружения
    api_id = os.getenv('TELEGRAM_API_ID')
    api_hash = os.getenv('TELEGRAM_API_HASH')
    phone = os.getenv('TELEGRAM_PHONE')
    chat_id = os.getenv('TELEGRAM_CHAT_ID')
    days_threshold = int(os.getenv('INACTIVE_DAYS', '30'))

    # Проверяем обязательные параметры
    if not all([api_id, api_hash, chat_id]):
        print("❌ Ошибка: не все обязательные переменные окружения установлены!")
        print("\nНеобходимые переменные:")
        print("  TELEGRAM_API_ID - API ID из https://my.telegram.org")
        print("  TELEGRAM_API_HASH - API Hash из https://my.telegram.org")
        print("  TELEGRAM_CHAT_ID - ID или username чата (например, @chatname)")
        print("\nОпциональные переменные:")
        print("  TELEGRAM_PHONE - номер телефона (если не указан, будет запрошен при запуске)")
        print("  INACTIVE_DAYS - количество дней неактивности (по умолчанию: 30)")
        sys.exit(1)

    if not phone:
        print("ℹ️  Номер телефона не указан в .env - будет запрошен интерактивно\n")

    print("🚀 Запуск Telegram Chat Activity Analyzer\n")

    cleaner = ChatCleaner(int(api_id), api_hash, phone)
    await cleaner.run(chat_id, days_threshold)


if __name__ == '__main__':
    asyncio.run(main())
