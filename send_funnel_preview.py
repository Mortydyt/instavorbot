#!/usr/bin/env python3
"""
Одноразовая отправка всех постов воронки (ветка default) пользователю для просмотра.
Запуск: из каталога instavorbot, с настроенным .env (BOT_TOKEN, FUNNEL_ONLY_USER_ID).

  ./venv/bin/python send_funnel_preview.py

Опционально: FUNNEL_PREVIEW_USER_ID=... переопределяет получателя.
"""
import asyncio
import os
import sys

from dotenv import load_dotenv

load_dotenv()

from aiogram import Bot
from funnel_messages import DEFAULT_FLOW
from funnel_service import (
    _keyboard_for_step,
    _text_for_step,
    send_html_with_optional_funnel_image,
)


async def main() -> None:
    token = os.getenv("BOT_TOKEN")
    uid_raw = os.getenv("FUNNEL_PREVIEW_USER_ID") or os.getenv("FUNNEL_ONLY_USER_ID")
    if not token or not uid_raw:
        print("Нужны BOT_TOKEN и FUNNEL_ONLY_USER_ID (или FUNNEL_PREVIEW_USER_ID) в .env", file=sys.stderr)
        sys.exit(1)
    user_id = int(uid_raw.strip())

    bot = Bot(token=token)
    try:
        await bot.send_message(
            user_id,
            "<b>Превью воронки</b> (default, все шаги подряд).",
            parse_mode="HTML",
        )
        await asyncio.sleep(0.4)

        for step_id, _delay in DEFAULT_FLOW:
            text = _text_for_step(step_id)
            kb = _keyboard_for_step(step_id, "default")
            await send_html_with_optional_funnel_image(
                bot, user_id, text, step_id, reply_markup=kb
            )
            await asyncio.sleep(0.5)

        await bot.send_message(
            user_id,
            "<i>Ветка Roadmap — тот же набор, но без шага «structure_pain» "
            "(текст про курсы и мотивацию).</i>",
            parse_mode="HTML",
        )
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
