from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

from app.keyboards import kb_main
from app.db import ensure_user

router = Router()

@router.message(CommandStart())
async def start(m: Message):
    await ensure_user(m.from_user.id)
    await m.answer(
        "💪 *Привіт!* Я твій персональний тренер у Telegram.\n\n"
        "Що вмію:\n"
        "• Вправи (додати/редагувати)\n"
        "• Шаблони тренувань + твої тренування\n"
        "• Лог тренувань (вага/повтори), PR, статистика\n"
        "• Календар тренувань\n"
        "• Абонемент (дати + ліміт тренувань)\n\n"
        "📌 Дати вводь у форматі YYYY-MM-DD",
        reply_markup=kb_main(),
        parse_mode="Markdown"
    )

@router.message(Command("menu"))
async def menu(m: Message):
    await m.answer("📍 Головне меню:", reply_markup=kb_main())

@router.message(F.text == "ℹ️ Допомога")
async def help_msg(m: Message):
    await m.answer(
        "ℹ️ *Лог тренування:*\n"
        "Вводь так: `40 10` (кг, повтори)\n"
        "Пропустити сет: `0`\n\n"
        "⚠️ Я не замінюю тренера/лікаря. Тренуйся без болю 🙂",
        parse_mode="Markdown",
        reply_markup=kb_main()
    )
