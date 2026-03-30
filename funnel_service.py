import asyncio
import logging
import time
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup

import funnel_db
from funnel_messages import (
    COMMUNITY_SUBSCRIPTION_BOT_URL,
    FUNNEL_CASE_EU_STREAM_URL,
    FUNNEL_LEAD_TEASER_DM_URL,
    lead_magnet_followup_text,
    FUNNEL_TEXTS,
    flow_for_track,
    followthesun_url,
    get_funnel_only_user_id,
)

logger = logging.getLogger(__name__)

_REVIEW_LEARN_MORE_STEPS = frozenset(
    {
        "review_ml_senior",
        "review_bp",
        "review_startup_140k",
        "review_backend_eu",
        "funnel_program",
    }
)

# Папка images/funnel/<step_id>/ — положите одно изображение; оно уйдёт вместе с постом.
FUNNEL_IMAGES_ROOT = Path(__file__).resolve().parent / "images" / "funnel"
# Сообщение после кнопки «Получить» — images/funnel/lead_followup/
LEAD_MAGNET_FOLLOWUP_MEDIA_ID = "lead_followup"
# Лимит подписи к фото в Telegram (символы)
_CAPTION_MAX_LEN = 1024


def funnel_step_image_path(step_id: str) -> str | None:
    """Первый jpg/jpeg/png/gif/webp в images/funnel/<step_id>/ или None."""
    base = FUNNEL_IMAGES_ROOT / step_id
    if not base.is_dir():
        return None
    for pattern in ("*.jpg", "*.jpeg", "*.png", "*.gif", "*.webp"):
        found = sorted(base.glob(pattern))
        if found:
            return str(found[0])
    return None


async def send_html_with_optional_funnel_image(
    bot: Bot,
    user_id: int,
    text: str,
    media_folder_id: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Текст как сообщение; если в папке есть фото — фото с подписью (или фото + текст, если длинно)."""
    path = funnel_step_image_path(media_folder_id)
    if path is None:
        await bot.send_message(
            user_id,
            text,
            reply_markup=reply_markup,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        return

    photo = FSInputFile(path)
    if len(text) <= _CAPTION_MAX_LEN:
        await bot.send_photo(
            user_id,
            photo,
            caption=text,
            reply_markup=reply_markup,
            parse_mode="HTML",
        )
    else:
        await bot.send_photo(user_id, photo)
        await bot.send_message(
            user_id,
            text,
            reply_markup=reply_markup,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )


def _lead_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Написать", url=FUNNEL_LEAD_TEASER_DM_URL)]
        ]
    )


def _write_dm_keyboard() -> InlineKeyboardMarkup:
    """Первые шаги воронки — кнопка в личку @followthesun (с префиллом и ref_bot)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Написать в личку",
                    url=followthesun_url("Привет! Зашёл из бота из воронки."),
                )
            ]
        ]
    )


def _case_eu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Посмотреть стрим с ответами на вопросы",
                    url=FUNNEL_CASE_EU_STREAM_URL,
                )
            ],
            [
                InlineKeyboardButton(
                    text="Написать в личку",
                    url=followthesun_url("Привет! Зашёл из бота по отзыву ученицы."),
                )
            ],
        ]
    )


def _learn_more_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Узнать подробнее",
                    url=followthesun_url("Привет! Зашёл из бота, хочу узнать подробнее."),
                )
            ]
        ]
    )


def _community_subscription_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Подписка",
                    url=COMMUNITY_SUBSCRIPTION_BOT_URL,
                )
            ]
        ]
    )


def _keyboard_for_step(step_id: str, track: str = "default") -> InlineKeyboardMarkup | None:
    if step_id in ("hook", "nudge", "structure_pain"):
        return _write_dm_keyboard()
    if step_id == "lead_teaser":
        # В ветке roadmap это 3-й пост — тоже с «Написать в личку»; в default 4-й — прежняя кнопка «Написать».
        if track == "roadmap":
            return _write_dm_keyboard()
        return _lead_keyboard()
    if step_id == "case_eu":
        return _case_eu_keyboard()
    if step_id == "community_subscription":
        return _community_subscription_keyboard()
    if step_id in _REVIEW_LEARN_MORE_STEPS:
        return _learn_more_keyboard()
    return None


def _text_for_step(step_id: str) -> str:
    return FUNNEL_TEXTS[step_id]


async def send_funnel_step(bot: Bot, user_id: int, track: str, step_index: int) -> None:
    flow = flow_for_track(track)
    if step_index >= len(flow):
        await funnel_db.advance_user(user_id, 0, step_index, True)
        return

    step_id, delay_after = flow[step_index]
    text = _text_for_step(step_id)
    kb = _keyboard_for_step(step_id, track)

    try:
        await send_html_with_optional_funnel_image(
            bot, user_id, text, step_id, reply_markup=kb
        )
    except TelegramForbiddenError:
        logger.warning("User %s blocked the bot; pausing funnel", user_id)
        await funnel_db.set_paused(user_id, True)
        await funnel_db.log_event(user_id, "funnel_blocked")
        return

    await funnel_db.log_event(user_id, f"sent_{step_id}")

    now = time.time()
    next_index = step_index + 1
    if next_index >= len(flow):
        await funnel_db.advance_user(user_id, now, next_index, True)
        await funnel_db.log_event(user_id, "funnel_completed")
    else:
        next_at = now + delay_after
        await funnel_db.advance_user(user_id, next_at, next_index, False)


async def process_due_funnel_messages(bot: Bot) -> None:
    now = time.time()
    rows = await funnel_db.fetch_due_users(now, get_funnel_only_user_id())
    for row in rows:
        uid = row["user_id"]
        await send_funnel_step(bot, uid, row["track"], row["step_index"])


async def funnel_scheduler_loop(bot: Bot, interval_sec: int = 60) -> None:
    while True:
        try:
            await process_due_funnel_messages(bot)
        except Exception:
            logger.exception("Funnel scheduler tick failed")
        await asyncio.sleep(interval_sec)


async def handle_lead_magnet_callback(bot: Bot, user_id: int) -> str:
    await funnel_db.log_event(user_id, "click_lead_magnet")
    await funnel_db.set_lead_magnet_clicked(user_id)
    return lead_magnet_followup_text()
