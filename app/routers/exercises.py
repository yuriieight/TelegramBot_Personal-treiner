from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from app.texts import BTN_EXERCISES, BTN_BACK, BTN_EX_ADD, BTN_EX_LIST, BTN_EX_SEARCH, BTN_EX_EDIT
from app.keyboards import kb_main, kb_back, ik_muscles, ik_equipment
from app.states import ExAdd, ExSearch, ExEdit
from app.utils import safe_text
from app import db

router = Router()

def _ex_menu_kb():
    from aiogram.utils.keyboard import ReplyKeyboardBuilder
    b = ReplyKeyboardBuilder()
    b.button(text=BTN_EX_ADD)
    b.button(text=BTN_EX_LIST)
    b.button(text=BTN_EX_SEARCH)
    b.button(text=BTN_EX_EDIT)
    b.button(text=BTN_BACK)
    b.adjust(2, 2, 1)
    return b.as_markup(resize_keyboard=True)

@router.message(F.text == BTN_EXERCISES)
async def ex_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📚 *Вправи*: обери дію", reply_markup=_ex_menu_kb(), parse_mode="Markdown")

@router.message(F.text == BTN_BACK)
async def back(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("📍 Головне меню:", reply_markup=kb_main())

@router.message(F.text == BTN_EX_ADD)
async def ex_add_start(m: Message, state: FSMContext):
    await state.set_state(ExAdd.name)
    await m.answer("Введи *назву вправи*:", parse_mode="Markdown", reply_markup=kb_back())

@router.message(ExAdd.name)
async def ex_add_name(m: Message, state: FSMContext):
    name = safe_text(m.text, 80)
    if len(name) < 3:
        await m.answer("Назва закоротка.")
        return
    await state.update_data(name=name)
    await state.set_state(ExAdd.muscle)
    await m.answer("Обери *групу м’язів*:", parse_mode="Markdown", reply_markup=ik_muscles("exadd"))

@router.callback_query(F.data.startswith("exadd:muscle:"), ExAdd.muscle)
async def ex_add_muscle(cb: CallbackQuery, state: FSMContext):
    muscle = cb.data.split("exadd:muscle:", 1)[1]
    await state.update_data(muscle=muscle)
    await state.set_state(ExAdd.equipment)
    await cb.message.edit_text("Обери *обладнання*:", parse_mode="Markdown", reply_markup=ik_equipment("exadd"))
    await cb.answer()

@router.callback_query(F.data.startswith("exadd:eq:"), ExAdd.equipment)
async def ex_add_eq(cb: CallbackQuery, state: FSMContext):
    eq = cb.data.split("exadd:eq:", 1)[1]
    await state.update_data(equipment=eq)
    await state.set_state(ExAdd.instructions)
    await cb.message.edit_text("Додай короткий опис/техніку (або `-` щоб пропустити):", parse_mode="Markdown")
    await cb.answer()

@router.message(ExAdd.instructions)
async def ex_add_finish(m: Message, state: FSMContext):
    data = await state.get_data()
    ins = m.text.strip()
    if ins == "-":
        ins = ""
    ins = safe_text(ins, 300)
    await db.ensure_user(m.from_user.id)
    try:
        await db.create_exercise(m.from_user.id, data["name"], data["muscle"], data["equipment"], ins)
        await m.answer("✅ Вправу додано!", reply_markup=kb_main())
    except Exception:
        await m.answer("⚠️ Не вдалося додати (можливо, така назва вже є).", reply_markup=kb_main())
    await state.clear()

@router.message(F.text == BTN_EX_LIST)
async def ex_list(m: Message):
    rows, total = await db.find_exercises(m.from_user.id, None, None, 0, page_size=50)
    lines = [f"📋 *Вправи* (перші 50 із {total}):", ""]
    for r in rows:
        owner = "моє" if r["user_id"] == m.from_user.id else "шаблон"
        lines.append(f"• {r['name']} — *{r['muscle']}* ({r['equipment']}) _[{owner}]_")
    await m.answer("\n".join(lines), parse_mode="Markdown")

@router.message(F.text == BTN_EX_SEARCH)
async def ex_search_start(m: Message, state: FSMContext):
    await state.set_state(ExSearch.query)
    await m.answer("Введи частину назви (напр. `жим`, `тяга`):", parse_mode="Markdown", reply_markup=kb_back())

@router.message(ExSearch.query)
async def ex_search_query(m: Message, state: FSMContext):
    q = safe_text(m.text, 50)
    await state.clear()
    rows, total = await db.find_exercises(m.from_user.id, None, q, 0, page_size=30)
    if not rows:
        await m.answer("Нічого не знайдено.")
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    for r in rows:
        b.button(text=f"ℹ️ {r['name'][:28]}", callback_data=f"ex:view:{r['id']}")
    b.adjust(1)
    await m.answer(f"Знайдено: *{total}* (показую 30). Обери:", parse_mode="Markdown", reply_markup=b.as_markup())

@router.callback_query(F.data.startswith("ex:view:"))
async def ex_view(cb: CallbackQuery):
    ex_id = int(cb.data.split("ex:view:", 1)[1])
    row = await db.get_exercise(ex_id, cb.from_user.id)
    if not row:
        await cb.answer("Не знайдено", show_alert=True)
        return
    owner = "Твоя" if row["user_id"] == cb.from_user.id else "Шаблон"
    txt = (
        f"🏷 *{row['name']}*\n"
        f"Група: *{row['muscle']}*\n"
        f"Обладнання: *{row['equipment']}*\n"
        f"Тип: _{owner}_\n\n"
        f"{row['instructions'] or '—'}"
    )
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    b.button(text="✏️ Редагувати", callback_data=f"ex:edit:{row['id']}")
    if row["user_id"] == cb.from_user.id:
        b.button(text="🗑 Видалити", callback_data=f"ex:del:{row['id']}")
    b.adjust(2)
    await cb.message.answer(txt, parse_mode="Markdown", reply_markup=b.as_markup())
    await cb.answer()

@router.message(F.text == BTN_EX_EDIT)
async def ex_edit_prompt(m: Message, state: FSMContext):
    await state.set_state(ExEdit.pick)
    await m.answer("Напиши назву/частину назви вправи:", reply_markup=kb_back())

@router.message(ExEdit.pick)
async def ex_edit_pick(m: Message, state: FSMContext):
    q = safe_text(m.text, 50)
    rows, _ = await db.find_exercises(m.from_user.id, None, q, 0, page_size=10)
    if not rows:
        await m.answer("Нічого не знайдено.")
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    for r in rows:
        b.button(text=f"✏️ {r['name'][:28]}", callback_data=f"ex:edit:{r['id']}")
    b.adjust(1)
    await m.answer("Обери:", reply_markup=b.as_markup())

@router.callback_query(F.data.startswith("ex:edit:"))
async def ex_edit_choose(cb: CallbackQuery, state: FSMContext):
    ex_id = int(cb.data.split("ex:edit:", 1)[1])
    row = await db.get_exercise(ex_id, cb.from_user.id)
    if not row:
        await cb.answer("Не знайдено", show_alert=True)
        return
    if row["user_id"] is None:
        ex_id = await db.clone_exercise_to_user(ex_id, cb.from_user.id)
        row = await db.get_exercise(ex_id, cb.from_user.id)
        await cb.message.answer("🧩 Це був шаблон. Я створив *твою копію* для редагування.", parse_mode="Markdown")

    await state.set_state(ExEdit.field)
    await state.update_data(ex_id=ex_id)

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    b.button(text="🏷 Назва", callback_data="exf:name")
    b.button(text="💪 Група", callback_data="exf:muscle")
    b.button(text="🧰 Обладнання", callback_data="exf:equipment")
    b.button(text="📝 Опис", callback_data="exf:instructions")
    b.adjust(2, 2)
    await cb.message.answer("Що редагуємо?", reply_markup=b.as_markup())
    await cb.answer()

@router.callback_query(F.data.startswith("exf:"), ExEdit.field)
async def ex_edit_field(cb: CallbackQuery, state: FSMContext):
    field = cb.data.split("exf:", 1)[1]
    await state.update_data(field=field)

    if field == "muscle":
        await cb.message.answer("Обери групу:", reply_markup=ik_muscles("exset"))
        await cb.answer()
        return
    if field == "equipment":
        await cb.message.answer("Обери обладнання:", reply_markup=ik_equipment("exset"))
        await cb.answer()
        return

    await state.set_state(ExEdit.new_value)
    await cb.message.answer("Введи нове значення (або `-` щоб очистити опис):", reply_markup=kb_back())
    await cb.answer()

@router.callback_query(F.data.startswith("exset:muscle:"), ExEdit.field)
async def ex_set_muscle(cb: CallbackQuery, state: FSMContext):
    muscle = cb.data.split("exset:muscle:", 1)[1]
    data = await state.get_data()
    await db.update_exercise(int(data["ex_id"]), "muscle", muscle)
    await cb.message.answer("✅ Оновлено.", reply_markup=kb_main())
    await state.clear()
    await cb.answer()

@router.callback_query(F.data.startswith("exset:eq:"), ExEdit.field)
async def ex_set_eq(cb: CallbackQuery, state: FSMContext):
    eq = cb.data.split("exset:eq:", 1)[1]
    data = await state.get_data()
    await db.update_exercise(int(data["ex_id"]), "equipment", eq)
    await cb.message.answer("✅ Оновлено.", reply_markup=kb_main())
    await state.clear()
    await cb.answer()

@router.message(ExEdit.new_value)
async def ex_set_value(m: Message, state: FSMContext):
    data = await state.get_data()
    ex_id = int(data["ex_id"])
    field = data["field"]
    v = m.text.strip()
    if field == "name":
        v = safe_text(v, 80)
        if len(v) < 3:
            await m.answer("Назва закоротка.")
            return
    elif field == "instructions":
        v = "" if v == "-" else safe_text(v, 300)
    else:
        v = safe_text(v, 120)
    try:
        await db.update_exercise(ex_id, field, v)
        await m.answer("✅ Оновлено!", reply_markup=kb_main())
    except Exception:
        await m.answer("⚠️ Не вдалося оновити (можливо, дубль назви).", reply_markup=kb_main())
    await state.clear()

@router.callback_query(F.data.startswith("ex:del:"))
async def ex_del(cb: CallbackQuery):
    ex_id = int(cb.data.split("ex:del:", 1)[1])
    row = await db.get_exercise(ex_id, cb.from_user.id)
    if not row or row["user_id"] != cb.from_user.id:
        await cb.answer("Можна видаляти тільки свої вправи.", show_alert=True)
        return
    await db.delete_exercise(ex_id)
    await cb.message.answer("🗑 Видалено.", reply_markup=kb_main())
    await cb.answer()
