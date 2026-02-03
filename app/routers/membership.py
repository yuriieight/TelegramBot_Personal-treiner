from datetime import date
from aiogram import Router, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext

# Додав імпорт BTN_MEMBERSHIP
from app.texts import BTN_BACK, BTN_MEM_SET, BTN_MEM_DELETE, BTN_MEMBERSHIP
from app.keyboards import kb_main, kb_back
from app.states import MembershipSet
from app.utils import parse_date
from app import db

router = Router()


def _mem_kb(has: bool):
    from aiogram.utils.keyboard import ReplyKeyboardBuilder
    b = ReplyKeyboardBuilder()
    b.button(text=BTN_MEM_SET)
    if has:
        b.button(text=BTN_MEM_DELETE)
    b.button(text=BTN_BACK)
    b.adjust(2, 1)
    return b.as_markup(resize_keyboard=True)


# Змінив фільтр на точне співпадіння з кнопкою
@router.message(F.text == BTN_MEMBERSHIP)
async def mem_menu(m: Message, state: FSMContext):
    await state.clear()
    try:
        # Переконаємося, що користувач існує в БД
        await db.ensure_user(m.from_user.id)

        row = await db.get_membership(m.from_user.id)
        if not row:
            await m.answer("🗓 Абонемент ще не заданий. Натисни ➕ Додати/оновити.", reply_markup=_mem_kb(False))
            return

        today = date.today().isoformat()
        # Перетворення в int для безпеки, якщо база поверне рядки
        total = int(row["total_sessions"])
        used = int(row["used_sessions"])
        left = total - used

        # Перевірка валідності (рядкове порівняння дати ISO працює коректно: "2026-02-03" <= "2026-03-03")
        active = (today <= str(row["valid_until"])) and (left > 0)
        status = "✅ Активний" if active else "⚠️ Неактивний"

        lines = [
            "🗓 *Абонемент:*",
            f"Статус: *{status}*",
            f"Куплено: *{row['purchased_on']}*",
            f"Дійсний до: *{row['valid_until']}*",
            f"Тренувань: *{used} / {total}*",
            f"Залишилось: *{left}*",
        ]
        await m.answer("\n".join(lines), parse_mode="Markdown", reply_markup=_mem_kb(True))
    except Exception as e:
        print(f"ERROR in membership: {e}")
        await m.answer("⚠️ Сталася помилка при отриманні даних абонемента.")


@router.message(F.text == BTN_BACK)
async def back(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📍 Головне меню:", reply_markup=kb_main())


@router.message(F.text == BTN_MEM_SET)
async def mem_set_start(m: Message, state: FSMContext):
    await state.clear()
    await state.set_state(MembershipSet.purchased)
    await m.answer("Введи дату покупки (YYYY-MM-DD):", reply_markup=kb_back())


@router.message(MembershipSet.purchased)
async def mem_set_purchased(m: Message, state: FSMContext):
    d = parse_date(m.text)
    if not d:
        await m.answer("Невірний формат. Приклад: 2026-02-03")
        return
    await state.update_data(purchased_on=d.isoformat())
    await state.set_state(MembershipSet.valid_until)
    await m.answer("Введи дату, до якої дійсний (YYYY-MM-DD):")


@router.message(MembershipSet.valid_until)
async def mem_set_until(m: Message, state: FSMContext):
    d = parse_date(m.text)
    if not d:
        await m.answer("Невірний формат. Приклад: 2026-03-03")
        return
    await state.update_data(valid_until=d.isoformat())
    await state.set_state(MembershipSet.total_sessions)
    await m.answer("Введи кількість тренувань в абонементі (напр. 12):")


@router.message(MembershipSet.total_sessions)
async def mem_set_total(m: Message, state: FSMContext):
    if not (m.text or "").strip().isdigit():
        await m.answer("Введи число, напр. 12.")
        return
    total = int(m.text)
    if not (1 <= total <= 500):
        await m.answer("Введи число 1..500.")
        return

    data = await state.get_data()
    await db.ensure_user(m.from_user.id)
    await db.upsert_membership(m.from_user.id, data["purchased_on"], data["valid_until"], total)
    await state.clear()
    await m.answer("✅ Абонемент збережено (лічильник обнулено).", reply_markup=kb_main())


@router.message(F.text == BTN_MEM_DELETE)
async def mem_delete(m: Message):
    await db.delete_membership(m.from_user.id)
    await m.answer("🗑 Абонемент видалено.", reply_markup=kb_main())