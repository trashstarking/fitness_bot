from aiogram import BaseMiddleware
from aiogram.types import Message
import logging

class LoggingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Message, data: dict):
        if isinstance(event, Message):
            user = event.from_user.first_name if event.from_user else "Unknown"
            logging.info(f"Сообщение от {user} (ID {event.from_user.id}): {event.text}")
        return await handler(event, data)