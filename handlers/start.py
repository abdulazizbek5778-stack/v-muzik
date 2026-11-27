import html
from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery

from database import Database
from keyboards import language_keyboard, main_menu_keyboard
from locales import t, SUPPORTED_LANGUAGES

router = Router()

SEARCH_BUTTON_TEXTS = {t(lang, "menu_search") for lang in SUPPORTED_LANGUAGES}
LANG_BUTTON_TEXTS = {t(lang, "menu_lang") for lang in SUPPORTED_LANGUAGES}
HELP_BUTTON_TEXTS = {t(lang, "menu_help") for lang in SUPPORTED_LANGUAGES}


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, db: Database) -> None:
    """
    /start buyrug'i:
    - Yangi foydalanuvchiga til tanlash tugmalarini ko'rsatadi.
    - Tilni avval tanlagan foydalanuvchiga bosh menyu va salomlashish xabarini yuboradi.
    """
    await state.clear()
    lang = await db.get_user_language(message.from_user.id)
    if lang is None:
        await message.answer(
            t("uz", "choose_language"),
            reply_markup=language_keyboard(),
        )
        return

    safe_name = html.escape(message.from_user.first_name or "")
    await message.answer(
        t(lang, "welcome", name=safe_name),
        reply_markup=main_menu_keyboard(lang),
    )


@router.message(Command("language"))
@router.message(F.text.in_(LANG_BUTTON_TEXTS))
async def cmd_language(message: Message, state: FSMContext, db: Database) -> None:
    """/language buyrug'i yoki 🌐 Til tugmasi orqali tilni o'zgartirish."""
    await state.clear()
    lang = await db.get_user_language(message.from_user.id) or "uz"
    await message.answer(
        t(lang, "choose_language"),
        reply_markup=language_keyboard(),
    )


@router.message(Command("help"))
@router.message(F.text.in_(HELP_BUTTON_TEXTS))
async def cmd_help(message: Message, state: FSMContext, db: Database) -> None:
    """/help buyrug'i yoki ℹ️ Yordam tugmasi: tanlangan tilda yordam xabarini ko'rsatadi."""
    await state.clear()
    lang = await db.get_user_language(message.from_user.id)
    if lang is None:
        await message.answer(
            t("uz", "select_lang_first"),
            reply_markup=language_keyboard(),
        )
        return
    await message.answer(t(lang, "help"), reply_markup=main_menu_keyboard(lang))


@router.message(F.text.in_(SEARCH_BUTTON_TEXTS))
async def cmd_search_prompt(message: Message, state: FSMContext, db: Database) -> None:
    """🔍 Musiqa qidirish tugmasi bosilganda qidiruv matnini so'raydi."""
    await state.clear()
    lang = await db.get_user_language(message.from_user.id)
    if lang is None:
        await message.answer(
            t("uz", "select_lang_first"),
            reply_markup=language_keyboard(),
        )
        return
    await message.answer(t(lang, "ask_search_query"))


@router.callback_query(F.data == "main_menu")
async def cb_main_menu(callback: CallbackQuery, state: FSMContext, db: Database) -> None:
    """🏠 Bosh menyu inline tugmasi."""
    await state.clear()
    lang = await db.get_user_language(callback.from_user.id) or "uz"
    await callback.message.answer(
        t(lang, "main_menu_text"),
        reply_markup=main_menu_keyboard(lang),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("lang:"))
async def cb_set_language(callback: CallbackQuery, db: Database) -> None:
    """Inline tugma orqali tanlangan tilni bazaga saqlaydi."""
    chosen_lang = callback.data.split(":", 1)[1]
    if chosen_lang not in SUPPORTED_LANGUAGES:
        await callback.answer()
        return

    is_new_user = (await db.get_user_language(callback.from_user.id)) is None
    await db.set_user_language(callback.from_user.id, chosen_lang)

    await callback.message.edit_text(t(chosen_lang, "language_changed"))
    safe_name = html.escape(callback.from_user.first_name or "")
    if is_new_user:
        await callback.message.answer(
            t(chosen_lang, "welcome", name=safe_name),
            reply_markup=main_menu_keyboard(chosen_lang),
        )
    else:
        await callback.message.answer(
            t(chosen_lang, "main_menu_text"),
            reply_markup=main_menu_keyboard(chosen_lang),
        )
    await callback.answer()
