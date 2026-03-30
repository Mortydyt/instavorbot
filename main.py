import asyncio
import logging
import os
from pathlib import Path
from urllib.parse import quote

import funnel_db
import funnel_service
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv
from funnel_messages import FIRST_FUNNEL_POST_DELAY_SEC, get_funnel_only_user_id

# Импортируем тексты сообщений из отдельного файла
from messages import (
    START_TEXT,
    ROADMAP_TEXT,
    MENTORSHIP_TEXT,
    ROADMAP_CONTACT_USERNAME,
    MENTORSHIP_CONTACT_USERNAME,
    WEBSITE_URL
)

# Загружаем переменные окружения
load_dotenv()

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Инициализация бота
_bot_token = os.getenv("BOT_TOKEN")
if not _bot_token:
    raise SystemExit("Укажите BOT_TOKEN в .env")
bot = Bot(token=_bot_token)
dp = Dispatcher()

_only_funnel_uid = get_funnel_only_user_id()
if _only_funnel_uid is not None:
    logging.info("Воронка в тест-режиме: только user_id=%s", _only_funnel_uid)


# Функция для получения фото из папки
def get_photo(folder_name: str) -> str | None:
    """
    Ищет картинку в указанной папке и возвращает путь к ней
    """
    base_path = Path(__file__).parent / "images" / folder_name
    if not base_path.exists():
        return None

    # Ищем изображение (jpg, png, gif, jpeg)
    for ext in ["*.jpg", "*.jpeg", "*.png", "*.gif", "*.webp"]:
        photos = list(base_path.glob(ext))
        if photos:
            return str(photos[0])

    return None


def get_main_keyboard(current_screen: str = "main"):
    """Создает клавиатуру главного меню"""
    builder = InlineKeyboardBuilder()
    # Добавляем информацию о текущем экране в callback_data
    builder.button(text="Менторство", callback_data=f"mentorship_from_{current_screen}")
    builder.button(text="Roadmap", callback_data=f"roadmap_from_{current_screen}")
    builder.button(text="Кто я такой и что делаю", url=WEBSITE_URL)
    builder.adjust(2, 1)
    return builder.as_markup()


def get_roadmap_keyboard(current_screen: str = "roadmap"):
    """Создает клавиатуру для Roadmap"""
    builder = InlineKeyboardBuilder()
    text = quote("Привет! Интересует Roadmap.")
    url = f"https://t.me/{ROADMAP_CONTACT_USERNAME}?text={text}"
    builder.button(text="Узнать подробнее", url=url)
    builder.button(text="Назад", callback_data=f"back_from_{current_screen}")
    builder.adjust(1)
    return builder.as_markup()


def get_mentorship_keyboard(current_screen: str = "mentorship"):
    """Создает клавиатуру для Менторства"""
    builder = InlineKeyboardBuilder()
    text = quote("Привет! Интересует менторство.")
    url = f"https://t.me/{MENTORSHIP_CONTACT_USERNAME}?text={text}"
    builder.button(text="Узнать подробнее", url=url)
    builder.button(text="Назад", callback_data=f"back_from_{current_screen}")
    builder.adjust(1)
    return builder.as_markup()


@dp.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    """
    Обработчик команды /start
    Отправляет приветственное сообщение с меню выбора формата
    """
    photo = get_photo("start")

    if photo:
        # Отправляем фото с подписью
        await message.answer_photo(
            photo=types.FSInputFile(photo),
            caption=START_TEXT,
            reply_markup=get_main_keyboard("main"),
            parse_mode="HTML"
        )
    else:
        # Если фото нет, отправляем просто текст
        await message.answer(
            START_TEXT,
            reply_markup=get_main_keyboard("main"),
            parse_mode="HTML"
        )

    # Прогрев: только выбранный user_id, если задан FUNNEL_ONLY_USER_ID в .env
    uid = message.from_user.id
    if _only_funnel_uid is None or uid == _only_funnel_uid:
        await funnel_db.ensure_funnel_row(uid, float(FIRST_FUNNEL_POST_DELAY_SEC))


@dp.message(Command("stopfunnel"))
async def stop_funnel_handler(message: Message) -> None:
    await funnel_db.set_paused(message.from_user.id, True)
    await funnel_db.log_event(message.from_user.id, "stopfunnel")
    await message.answer(
        "Ок, догревающие сообщения остановлены.\n"
        "Меню бота как раньше — Roadmap, менторство и сайт на месте."
    )


@dp.callback_query(lambda c: c.data == "funnel:lead")
async def funnel_lead_callback(callback: CallbackQuery) -> None:
    text = await funnel_service.handle_lead_magnet_callback(bot, callback.from_user.id)
    await funnel_service.send_html_with_optional_funnel_image(
        bot,
        callback.from_user.id,
        text,
        funnel_service.LEAD_MAGNET_FOLLOWUP_MEDIA_ID,
    )
    await callback.answer()


@dp.callback_query(lambda c: c.data and c.data.startswith("roadmap_from_"))
async def roadmap_callback_handler(callback: CallbackQuery) -> None:
    """
    Обработчик нажатия на кнопку 'Roadmap'
    """
    # Парсим callback_data: "roadmap_from_main" или "roadmap_from_mentorship"
    parts = callback.data.split("_from_")
    from_screen = parts[1] if len(parts) > 1 else "main"

    photo = get_photo("roadmap")

    # Если пришли с главного меню - отправляем новое сообщение
    if from_screen == "main":
        if photo:
            await callback.message.answer_photo(
                photo=types.FSInputFile(photo),
                caption=ROADMAP_TEXT,
                reply_markup=get_roadmap_keyboard("roadmap"),
                parse_mode="HTML"
            )
        else:
            await callback.message.answer(
                ROADMAP_TEXT,
                reply_markup=get_roadmap_keyboard("roadmap"),
                parse_mode="HTML"
            )
    else:
        # Если пришли с другого экрана - редактируем сообщение
        try:
            if photo:
                await callback.message.edit_caption(
                    caption=ROADMAP_TEXT,
                    reply_markup=get_roadmap_keyboard("roadmap"),
                    parse_mode="HTML"
                )
            else:
                await callback.message.edit_text(
                    text=ROADMAP_TEXT,
                    reply_markup=get_roadmap_keyboard("roadmap"),
                    parse_mode="HTML"
                )
        except Exception as e:
            logging.warning(f"Failed to edit: {e}")
            # Fallback - отправляем новое
            if photo:
                await callback.message.answer_photo(
                    photo=types.FSInputFile(photo),
                    caption=ROADMAP_TEXT,
                    reply_markup=get_roadmap_keyboard("roadmap"),
                    parse_mode="HTML"
                )
            else:
                await callback.message.answer(
                    ROADMAP_TEXT,
                    reply_markup=get_roadmap_keyboard("roadmap"),
                    parse_mode="HTML"
                )

    row = await funnel_db.get_user(callback.from_user.id)
    if row is not None and row["track"] != "roadmap":
        await funnel_db.set_track_roadmap(callback.from_user.id, row["step_index"])
        await funnel_db.log_event(callback.from_user.id, "track_roadmap")

    await callback.answer()


@dp.callback_query(lambda c: c.data and c.data.startswith("mentorship_from_"))
async def mentorship_callback_handler(callback: CallbackQuery) -> None:
    """
    Обработчик нажатия на кнопку 'Менторство'
    """
    # Парсим callback_data
    parts = callback.data.split("_from_")
    from_screen = parts[1] if len(parts) > 1 else "main"

    photo = get_photo("mentorship")

    # Если пришли с главного меню - отправляем новое сообщение
    if from_screen == "main":
        if photo:
            await callback.message.answer_photo(
                photo=types.FSInputFile(photo),
                caption=MENTORSHIP_TEXT,
                reply_markup=get_mentorship_keyboard("mentorship"),
                parse_mode="HTML"
            )
        else:
            await callback.message.answer(
                MENTORSHIP_TEXT,
                reply_markup=get_mentorship_keyboard("mentorship"),
                parse_mode="HTML"
            )
    else:
        # Если пришли с другого экрана - редактируем сообщение
        try:
            if photo:
                await callback.message.edit_caption(
                    caption=MENTORSHIP_TEXT,
                    reply_markup=get_mentorship_keyboard("mentorship"),
                    parse_mode="HTML"
                )
            else:
                await callback.message.edit_text(
                    text=MENTORSHIP_TEXT,
                    reply_markup=get_mentorship_keyboard("mentorship"),
                    parse_mode="HTML"
                )
        except Exception as e:
            logging.warning(f"Failed to edit: {e}")
            # Fallback
            if photo:
                await callback.message.answer_photo(
                    photo=types.FSInputFile(photo),
                    caption=MENTORSHIP_TEXT,
                    reply_markup=get_mentorship_keyboard("mentorship"),
                    parse_mode="HTML"
                )
            else:
                await callback.message.answer(
                    MENTORSHIP_TEXT,
                    reply_markup=get_mentorship_keyboard("mentorship"),
                    parse_mode="HTML"
                )

    await callback.answer()


@dp.callback_query(lambda c: c.data and c.data.startswith("back_from_"))
async def back_to_main_handler(callback: CallbackQuery) -> None:
    """
    Обработчик нажатия на кнопку 'Назад'
    """
    photo = get_photo("start")

    # Редактируем сообщение обратно в главное меню
    try:
        if photo:
            await callback.message.edit_caption(
                caption=START_TEXT,
                reply_markup=get_main_keyboard("main"),
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                text=START_TEXT,
                reply_markup=get_main_keyboard("main"),
                parse_mode="HTML"
            )
    except Exception as e:
        logging.warning(f"Failed to edit: {e}")
        # Fallback
        if photo:
            await callback.message.answer_photo(
                photo=types.FSInputFile(photo),
                caption=START_TEXT,
                reply_markup=get_main_keyboard("main"),
                parse_mode="HTML"
            )
        else:
            await callback.message.answer(
                START_TEXT,
                reply_markup=get_main_keyboard("main"),
                parse_mode="HTML"
            )

    await callback.answer()


async def main() -> None:
    """
    Главная функция для запуска бота
    """
    await funnel_db.init_db()
    asyncio.create_task(funnel_service.funnel_scheduler_loop(bot))

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Бот остановлен")
